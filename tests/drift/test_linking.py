import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from revenant.drift.linking import ambiguous_reference_errors, candidate_specs, covers, ghost_findings, requirement_sort_key, spec_index, traced_requirement_numbers
from revenant.models import CodeElement, Criterion, ErrorKind, FunctionSignature, Location, Requirement, Severity, Spec, SpecReference, Status
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

LINKING_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "drift" / "linking.py"
LOCATION = Location(file="candy_ledger/routes.py", line=4)


def make_spec(name: str, ids: list[str]) -> Spec:
    """A spec whose requirements define exactly the IDs given (`REQ-N` and `REQ-N.M`)."""
    criteria: dict[int, set[int]] = {}
    for requirement_id in ids:
        numbers = [int(part) for part in requirement_id.removeprefix("REQ-").split(".")]
        criteria.setdefault(numbers[0], set())
        if len(numbers) == 2:
            criteria[numbers[0]].add(numbers[1])
    requirements = tuple(
        Requirement(
            number=number,
            criteria=tuple(Criterion(number=m, text="text", location=LOCATION) for m in sorted(found)),
            location=LOCATION,
        )
        for number, found in sorted(criteria.items())
    )
    return Spec(name=name, requirements=requirements)


def reference(text: str, line: int = 4) -> SpecReference:
    spec, separator, requirement_id = text.rpartition("/")
    return SpecReference(spec=spec if separator else None, requirement_id=requirement_id, location=Location(file="candy_ledger/routes.py", line=line))


def element(name: str, *references: SpecReference) -> CodeElement:
    return CodeElement(
        file="candy_ledger/routes.py",
        qualified_name=name,
        shape=FunctionSignature(name=name),
        references=tuple(references),
        location=LOCATION,
    )


# Coverage (5.6, 5.7)


@pytest.mark.parametrize(
    ("reference_id", "target_id", "expected"),
    [
        ("REQ-1", "REQ-1", True),
        ("REQ-1", "REQ-1.2", True),
        ("REQ-1", "REQ-1.2.3", True),
        ("REQ-1.2", "REQ-1.2", True),
        ("REQ-1.2", "REQ-1", False),
        ("REQ-1.2", "REQ-1.3", False),
        ("REQ-1", "REQ-10", False),
        ("REQ-1", "REQ-10.1", False),
        ("REQ-1", "REQ-11", False),
        ("REQ-2.1", "REQ-2.10", False),
        ("REQ-2", "REQ-2.10", True),
    ],
)
def test_coverage_table(reference_id: str, target_id: str, expected: bool) -> None:
    assert covers(reference_id, target_id) is expected


numbers_lists = st.lists(st.integers(min_value=1, max_value=12), min_size=1, max_size=3)


@given(numbers_lists, numbers_lists)
def test_coverage_is_a_numeric_prefix_relation(reference: list[int], target: list[int]) -> None:
    def text(numbers: list[int]) -> str:
        return "REQ-" + ".".join(str(number) for number in numbers)

    assert covers(text(reference), text(target)) is (target[: len(reference)] == reference)


# Sort key (15.3)


def test_requirement_ids_sort_by_number_not_text() -> None:
    assert sorted(["REQ-10", "REQ-2.1", "REQ-2"], key=requirement_sort_key) == ["REQ-2", "REQ-2.1", "REQ-10"]


def test_the_sort_key_ignores_the_spec_name() -> None:
    assert requirement_sort_key("candy-ledger/REQ-2.1") == (2, 1)


@given(st.lists(st.tuples(st.integers(min_value=1, max_value=30), st.integers(min_value=0, max_value=9)), min_size=2, max_size=8))
def test_sort_key_matches_the_numeric_order_of_generated_ids(pairs: list[tuple[int, int]]) -> None:
    ids = [f"REQ-{number}" if sub == 0 else f"REQ-{number}.{sub}" for number, sub in pairs]

    ordered = sorted(ids, key=requirement_sort_key)

    assert ordered == sorted(ids, key=lambda text: tuple(int(part) for part in text.removeprefix("REQ-").split(".")))


# Index and resolution (3.9, 3.10)


def test_the_index_maps_each_spec_to_the_ids_it_defines() -> None:
    index = spec_index([make_spec("candy-ledger", ["REQ-1", "REQ-1.2", "REQ-2"]), make_spec("archive", ["REQ-9"])])

    assert index == {"candy-ledger": frozenset({"REQ-1", "REQ-1.2", "REQ-2"}), "archive": frozenset({"REQ-9"})}


INDEX = spec_index([make_spec("candy-ledger", ["REQ-1", "REQ-1.2", "REQ-2"]), make_spec("archive", ["REQ-1", "REQ-9"])])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("candy-ledger/REQ-1.2", ("candy-ledger",)),
        ("archive/REQ-1", ("archive",)),
        ("candy-ledger/REQ-9", ()),
        ("missing/REQ-1", ()),
        ("REQ-2", ("candy-ledger",)),
        ("REQ-9", ("archive",)),
        ("REQ-1", ("archive", "candy-ledger")),
        ("REQ-42", ()),
    ],
)
def test_candidate_specs_for_qualified_plain_ambiguous_and_unknown_references(text: str, expected: tuple[str, ...]) -> None:
    assert candidate_specs(reference(text), INDEX) == expected


# Ambiguity (3.11)


def test_an_ambiguous_plain_reference_is_an_error_at_its_tag_naming_both_specs() -> None:
    errors = ambiguous_reference_errors([element("add", reference("REQ-1", line=7))], INDEX)

    assert [error.kind for error in errors] == [ErrorKind.AMBIGUOUS_REFERENCE]
    assert errors[0].location == Location(file="candy_ledger/routes.py", line=7)
    assert "archive, candy-ledger" in errors[0].message
    assert "'archive/REQ-1'" in errors[0].message


def test_qualified_references_and_unique_plain_references_are_never_ambiguous() -> None:
    errors = ambiguous_reference_errors([element("add", reference("REQ-1.2"), reference("archive/REQ-1"), reference("REQ-9"))], INDEX)

    assert errors == []


def test_each_ambiguous_tag_is_reported_once_per_element_that_carries_it() -> None:
    errors = ambiguous_reference_errors([element("a", reference("REQ-1")), element("b", reference("REQ-1"), reference("REQ-1"))], INDEX)

    assert len(errors) == 3


# Tracing (8.3, 8.4)


def test_tracing_counts_a_requirement_for_its_own_id_or_any_criterion_within_the_spec() -> None:
    elements = [element("add", reference("candy-ledger/REQ-1.2")), element("list", reference("candy-ledger/REQ-2")), element("other", reference("archive/REQ-9"))]

    assert traced_requirement_numbers("candy-ledger", elements, INDEX) == frozenset({1, 2})
    assert traced_requirement_numbers("archive", elements, INDEX) == frozenset({9})


def test_a_tag_naming_another_spec_does_not_trace_a_requirement_here() -> None:
    assert traced_requirement_numbers("candy-ledger", [element("x", reference("archive/REQ-2"))], INDEX) == frozenset()


def test_an_unknown_tag_traces_nothing() -> None:
    assert traced_requirement_numbers("candy-ledger", [element("x", reference("candy-ledger/REQ-9"))], INDEX) == frozenset()


# Design conformance and tags


@pytest.mark.parametrize(
    "name",
    ["covers", "spec_index", "candidate_specs", "ambiguous_reference_errors", "traced_requirement_numbers", "ghost_findings", "requirement_sort_key"],
)
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(LINKING_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {
        "covers": covers,
        "spec_index": spec_index,
        "candidate_specs": candidate_specs,
        "ambiguous_reference_errors": ambiguous_reference_errors,
        "traced_requirement_numbers": traced_requirement_numbers,
        "ghost_findings": ghost_findings,
        "requirement_sort_key": requirement_sort_key,
    }[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Unknown references (9.1, 9.2, 10.2, 10.7)


def test_a_plain_reference_that_no_spec_defines_is_a_ghost_with_a_hint_and_a_code_location_only() -> None:
    (finding,) = ghost_findings([element("add", reference("REQ-7", line=12))], INDEX)

    assert finding.status is Status.GHOST
    assert finding.severity is Severity.MEDIUM
    assert finding.id == "ghost/candy_ledger/routes.py/add/REQ-7"
    assert finding.subject == "add"
    assert finding.requirement_ids == ("REQ-7",)
    assert finding.spec is None
    assert finding.spec_location is None
    assert finding.code_location == Location(file="candy_ledger/routes.py", line=12)
    assert finding.hint == "No spec defines `REQ-7`. Correct the tag, or add the requirement to requirements.md."
    assert finding.differences == () and finding.fixes == ()


def test_a_qualified_reference_to_an_unknown_spec_names_that_spec_in_its_id_and_hint() -> None:
    (finding,) = ghost_findings([element("add", reference("candy-legder/REQ-2"))], INDEX)

    assert finding.id == "ghost/candy_ledger/routes.py/add/candy-legder/REQ-2"
    assert finding.spec == "candy-legder"
    assert finding.hint == "There is no spec named `candy-legder`. Correct the spec name in the tag."


def test_a_qualified_reference_to_a_known_spec_that_lacks_the_id_says_which_spec_it_checked() -> None:
    (finding,) = ghost_findings([element("add", reference("candy-ledger/REQ-9"))], INDEX)

    assert finding.spec == "candy-ledger"
    assert finding.hint == "The spec `candy-ledger` does not define `REQ-9`. Correct the tag, or add the requirement to requirements.md."


def test_each_unknown_reference_on_one_element_is_its_own_finding() -> None:
    findings = ghost_findings([element("add", reference("REQ-7"), reference("REQ-8"), reference("REQ-1.2"))], INDEX)

    assert [finding.requirement_ids for finding in findings] == [("REQ-7",), ("REQ-8",)]
    assert len({finding.id for finding in findings}) == 2


def test_known_and_ambiguous_references_are_not_ghosts() -> None:
    references = [reference("REQ-1.2"), reference("candy-ledger/REQ-2"), reference("archive/REQ-9"), reference("REQ-1")]

    assert ghost_findings([element("add", *references)], INDEX) == []
    assert ghost_findings([], INDEX) == []


def test_ghost_ids_hold_no_line_numbers() -> None:
    first = ghost_findings([element("add", reference("REQ-7", line=12))], INDEX)
    moved = ghost_findings([element("add", reference("REQ-7", line=400))], INDEX)

    assert [finding.id for finding in first] == [finding.id for finding in moved]


def test_ghost_hints_are_one_line() -> None:
    texts = ["REQ-7", "candy-legder/REQ-2", "candy-ledger/REQ-9"]

    findings = ghost_findings([element("add", *(reference(text) for text in texts))], INDEX)

    assert len(findings) == 3
    assert all(finding.hint is not None and "\n" not in finding.hint for finding in findings)

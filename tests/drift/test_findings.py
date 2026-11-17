import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from revenant.drift.findings import dead_findings, finding_id, highest_severity, mention_unattached_comments, paired_finding, requirement_findings, severity_of
from revenant.drift.linking import spec_index
from revenant.models import (
    ClassShape,
    CodeElement,
    FindingKind,
    Criterion,
    Difference,
    DifferenceKind,
    Finding,
    FunctionSignature,
    InterfaceDeclaration,
    Location,
    Pairing,
    Parameter,
    ParameterKind,
    Requirement,
    ScanWarning,
    Severity,
    Spec,
    SpecReference,
    Status,
    WarningKind,
)
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

FINDINGS_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "drift" / "findings.py"
SEVERITY_TABLE = {
    DifferenceKind.NAME: Severity.HIGH,
    DifferenceKind.PARAMETER_MISSING_IN_CODE: Severity.HIGH,
    DifferenceKind.PARAMETER_EXTRA_IN_CODE: Severity.HIGH,
    DifferenceKind.PARAMETER_NAME: Severity.HIGH,
    DifferenceKind.PARAMETER_KIND: Severity.HIGH,
    DifferenceKind.PARAMETER_OPTIONALITY: Severity.HIGH,
    DifferenceKind.PARAMETER_ANNOTATION: Severity.MEDIUM,
    DifferenceKind.PARAMETER_DEFAULT: Severity.LOW,
    DifferenceKind.RETURN_ANNOTATION: Severity.MEDIUM,
    DifferenceKind.FIELD_MISSING_IN_CODE: Severity.HIGH,
    DifferenceKind.FIELD_EXTRA_IN_CODE: Severity.HIGH,
    DifferenceKind.FIELD_OPTIONALITY: Severity.HIGH,
    DifferenceKind.FIELD_ANNOTATION: Severity.MEDIUM,
    DifferenceKind.FIELD_DEFAULT: Severity.LOW,
    DifferenceKind.FIELD_DEFAULT_FACTORY: Severity.LOW,
}


def declaration(ids: tuple[str, ...] = ("REQ-2.1",), name: str = "add_candy", line: int = 41) -> InterfaceDeclaration:
    return InterfaceDeclaration(
        spec="candy-ledger",
        requirement_ids=ids,
        qualified_name=name,
        shape=FunctionSignature(name=name, parameters=(Parameter(name="count", kind=ParameterKind.POSITIONAL_OR_KEYWORD, default="1"),)),
        location=Location(file=".kiro/specs/candy-ledger/design.md", line=line),
        block_first_line=line - 1,
        block_last_line=line + 4,
    )


def code(name: str = "add_candy", default: str | None = "10", line: int = 18) -> CodeElement:
    return CodeElement(
        file="candy_ledger/routes.py",
        qualified_name=name,
        shape=FunctionSignature(name=name, parameters=(Parameter(name="count", kind=ParameterKind.POSITIONAL_OR_KEYWORD, default=default),)),
        references=(SpecReference(spec="candy-ledger", requirement_id="REQ-2.1", location=Location(file="candy_ledger/routes.py", line=line)),),
        location=Location(file="candy_ledger/routes.py", line=line),
    )


# Severity table (10.4, 10.5)


@pytest.mark.parametrize("kind", list(DifferenceKind))
def test_every_difference_kind_has_the_severity_from_the_design(kind: DifferenceKind) -> None:
    assert severity_of(kind) is SEVERITY_TABLE[kind]


def test_the_table_covers_every_kind_exactly_once() -> None:
    assert set(SEVERITY_TABLE) == set(DifferenceKind)


# Highest severity (10.6)


def difference(kind: DifferenceKind) -> Difference:
    return Difference(kind=kind, subject="x")


def test_no_differences_give_severity_none() -> None:
    assert highest_severity([]) is Severity.NONE


def test_the_highest_severity_among_several_differences_wins() -> None:
    assert highest_severity([difference(DifferenceKind.PARAMETER_DEFAULT), difference(DifferenceKind.PARAMETER_NAME)]) is Severity.HIGH
    assert highest_severity([difference(DifferenceKind.PARAMETER_DEFAULT), difference(DifferenceKind.RETURN_ANNOTATION)]) is Severity.MEDIUM
    assert highest_severity([difference(DifferenceKind.PARAMETER_DEFAULT)]) is Severity.LOW


# Finding IDs (10.1, 10.3)


def test_the_id_is_spec_first_requirement_and_qualified_name() -> None:
    assert finding_id(declaration()) == "candy-ledger/REQ-2.1/add_candy"


def test_the_first_requirement_is_the_lowest_in_numeric_order() -> None:
    assert finding_id(declaration(("REQ-10", "REQ-2.1", "REQ-2"))) == "candy-ledger/REQ-2/add_candy"
    assert finding_id(declaration(("REQ-10", "REQ-2.1"))) == "candy-ledger/REQ-2.1/add_candy"


@given(st.integers(min_value=1, max_value=100_000), st.integers(min_value=1, max_value=100_000))
def test_ids_do_not_change_when_lines_move(first_line: int, second_line: int) -> None:
    assert finding_id(declaration(line=first_line)) == finding_id(declaration(line=second_line))


# Paired findings (6.1, 6.4, 10.1)


def test_a_matching_pair_gives_an_alive_finding_with_no_severity() -> None:
    finding = paired_finding(Pairing(declaration=declaration(), element=code(default="1")))

    assert finding.status is Status.ALIVE
    assert finding.severity is Severity.NONE
    assert finding.differences == ()
    assert finding.fixes == () and finding.hint is None


def test_a_differing_pair_gives_a_haunted_finding_with_the_highest_severity() -> None:
    finding = paired_finding(Pairing(declaration=declaration(), element=code(default="10")))

    assert isinstance(finding, Finding)
    assert finding.status is Status.HAUNTED
    assert finding.severity is Severity.LOW
    assert [(item.kind, item.spec_value, item.code_value) for item in finding.differences] == [(DifferenceKind.PARAMETER_DEFAULT, "1", "10")]


def test_a_finding_carries_both_locations_and_the_declared_requirements() -> None:
    finding = paired_finding(Pairing(declaration=declaration(("REQ-2.1", "REQ-3")), element=code(line=18)))

    assert finding.id == "candy-ledger/REQ-2.1/add_candy"
    assert finding.spec == "candy-ledger"
    assert finding.requirement_ids == ("REQ-2.1", "REQ-3")
    assert finding.subject == "add_candy"
    assert finding.spec_location == Location(file=".kiro/specs/candy-ledger/design.md", line=41)
    assert finding.code_location == Location(file="candy_ledger/routes.py", line=18)


def test_an_unpaired_declaration_is_not_a_paired_finding() -> None:
    with pytest.raises(ValueError):
        paired_finding(Pairing(declaration=declaration(), element=None))


# Design conformance and tags


@pytest.mark.parametrize(
    "name",
    ["severity_of", "highest_severity", "finding_id", "paired_finding", "dead_findings", "requirement_findings", "mention_unattached_comments"],
)
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(FINDINGS_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {
        "severity_of": severity_of,
        "highest_severity": highest_severity,
        "finding_id": finding_id,
        "paired_finding": paired_finding,
        "dead_findings": dead_findings,
        "requirement_findings": requirement_findings,
        "mention_unattached_comments": mention_unattached_comments,
    }[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


# Unpaired declarations (8.1, 8.2, 10.2, 10.7)


def class_declaration(*methods: str) -> InterfaceDeclaration:
    return InterfaceDeclaration(
        spec="candy-ledger",
        requirement_ids=("REQ-2.1",),
        qualified_name="CandyLedger",
        shape=ClassShape(name="CandyLedger", methods=tuple(FunctionSignature(name=name) for name in methods)),
        location=Location(file=".kiro/specs/candy-ledger/design.md", line=50),
        block_first_line=49,
        block_last_line=60,
    )


def method_declaration(name: str = "add") -> InterfaceDeclaration:
    return InterfaceDeclaration(
        spec="candy-ledger",
        requirement_ids=("REQ-2.1",),
        qualified_name=f"CandyLedger.{name}",
        shape=FunctionSignature(name=name),
        location=Location(file=".kiro/specs/candy-ledger/design.md", line=52),
        block_first_line=49,
        block_last_line=60,
    )


def class_element(methods: tuple[str, ...] = ()) -> CodeElement:
    return CodeElement(
        file="candy_ledger/models.py",
        qualified_name="CandyLedger",
        shape=ClassShape(name="CandyLedger", methods=tuple(FunctionSignature(name=name) for name in methods)),
        references=(SpecReference(spec="candy-ledger", requirement_id="REQ-2.1", location=Location(file="candy_ledger/models.py", line=10)),),
        location=Location(file="candy_ledger/models.py", line=10),
    )


def test_an_unpaired_declaration_gives_one_dead_finding_at_its_design_location() -> None:
    (finding,) = dead_findings([Pairing(declaration=declaration(), element=None)])

    assert finding.status is Status.DEAD
    assert finding.severity is Severity.HIGH
    assert finding.id == "candy-ledger/REQ-2.1/add_candy"
    assert finding.subject == "add_candy"
    assert finding.requirement_ids == ("REQ-2.1",)
    assert finding.spec == "candy-ledger"
    assert finding.spec_location == Location(file=".kiro/specs/candy-ledger/design.md", line=41)
    assert finding.code_location is None
    assert finding.differences == () and finding.fixes == ()


def test_a_paired_declaration_gives_no_dead_finding() -> None:
    assert dead_findings([Pairing(declaration=declaration(), element=code())]) == []


def test_the_dead_hint_is_one_line_and_names_the_declaration_and_a_qualified_tag() -> None:
    (finding,) = dead_findings([Pairing(declaration=declaration(("REQ-10", "REQ-2.1")), element=None)])

    assert finding.hint == (
        'No code is linked to `add_candy`. Tag its implementation with `@implements("candy-ledger/REQ-2.1")`, '
        "or remove the declaration from design.md."
    )
    assert "\n" not in finding.hint


def test_a_method_of_a_dead_class_is_not_reported_on_its_own() -> None:
    findings = dead_findings(
        [
            Pairing(declaration=class_declaration("add"), element=None),
            Pairing(declaration=method_declaration("add"), element=None),
        ]
    )

    assert [finding.subject for finding in findings] == ["CandyLedger"]


def test_a_declared_method_missing_from_a_paired_class_is_dead() -> None:
    findings = dead_findings(
        [
            Pairing(declaration=class_declaration("add"), element=class_element()),
            Pairing(declaration=method_declaration("add"), element=None),
        ]
    )

    assert [finding.subject for finding in findings] == ["CandyLedger.add"]
    assert findings[0].hint is not None and '`@implements("candy-ledger/REQ-2.1")`' in findings[0].hint


def test_a_declared_method_with_code_gives_no_dead_finding() -> None:
    findings = dead_findings(
        [
            Pairing(declaration=class_declaration("add"), element=class_element(("add",))),
            Pairing(declaration=method_declaration("add"), element=code()),
        ]
    )

    assert findings == []


# Requirements without declarations (8.3, 8.4, 8.5, 10.1)


def requirement(number: int, criteria: tuple[int, ...] = (), line: int = 30) -> Requirement:
    file = ".kiro/specs/candy-ledger/requirements.md"
    return Requirement(
        number=number,
        title=f"Requirement {number}",
        user_story=None,
        criteria=tuple(Criterion(number=item, text="text", location=Location(file=file, line=line + item)) for item in criteria),
        location=Location(file=file, line=line),
    )


def spec_of(requirements: tuple[Requirement, ...], interfaces: tuple[InterfaceDeclaration, ...] = ()) -> Spec:
    return Spec(name="candy-ledger", requirements=requirements, interfaces=interfaces)


def tag(requirement_id: str, file: str = "candy_ledger/routes.py", line: int = 18, spec: str | None = None) -> CodeElement:
    return CodeElement(
        file=file,
        qualified_name=f"handler_{line}",
        shape=FunctionSignature(name=f"handler_{line}"),
        references=(SpecReference(spec=spec, requirement_id=requirement_id, location=Location(file=file, line=line)),),
        location=Location(file=file, line=line),
    )


def test_a_traced_requirement_without_declarations_gives_an_alive_finding() -> None:
    spec = spec_of((requirement(3, line=30),))

    findings, untraced = requirement_findings(spec, [tag("REQ-3", line=18)], spec_index([spec]))

    assert untraced == []
    (finding,) = findings
    assert finding.id == "candy-ledger/REQ-3"
    assert finding.status is Status.ALIVE and finding.severity is Severity.NONE
    assert finding.subject == "REQ-3" and finding.requirement_ids == ("REQ-3",)
    assert finding.spec == "candy-ledger"
    assert finding.spec_location == Location(file=".kiro/specs/candy-ledger/requirements.md", line=30)
    assert finding.code_location == Location(file="candy_ledger/routes.py", line=18)
    assert finding.differences == () and finding.hint is None and finding.fixes == ()


def test_a_criterion_tag_traces_its_requirement() -> None:
    spec = spec_of((requirement(1, criteria=(2,)),))

    findings, untraced = requirement_findings(spec, [tag("REQ-1.2")], spec_index([spec]))

    assert [finding.id for finding in findings] == ["candy-ledger/REQ-1"]
    assert untraced == []


def test_a_qualified_tag_naming_this_spec_traces_the_requirement() -> None:
    spec = spec_of((requirement(3),))

    findings, _ = requirement_findings(spec, [tag("REQ-3", spec="candy-ledger")], spec_index([spec]))

    assert [finding.id for finding in findings] == ["candy-ledger/REQ-3"]


def test_a_tag_naming_another_spec_does_not_trace_this_one() -> None:
    spec = spec_of((requirement(3),))

    findings, untraced = requirement_findings(spec, [tag("REQ-3", spec="other-spec")], spec_index([spec]))

    assert findings == []
    assert untraced == ["candy-ledger/REQ-3"]


def test_a_requirement_with_no_tag_and_no_declaration_is_untraced_and_gets_no_finding() -> None:
    spec = spec_of((requirement(3),))

    assert requirement_findings(spec, [], spec_index([spec])) == ([], ["candy-ledger/REQ-3"])


def test_a_declaration_for_the_requirement_or_one_of_its_criteria_leaves_it_out_of_both_lists() -> None:
    spec = spec_of(
        (requirement(1), requirement(2, criteria=(1,))),
        interfaces=(declaration(("REQ-1",), name="first", line=5), declaration(("REQ-2.1",), name="second", line=9)),
    )

    assert requirement_findings(spec, [], spec_index([spec])) == ([], [])


def test_a_tag_on_a_neighbouring_number_does_not_trace_a_requirement() -> None:
    spec = spec_of((requirement(1), requirement(10)))

    findings, untraced = requirement_findings(spec, [tag("REQ-10")], spec_index([spec]))

    assert [finding.id for finding in findings] == ["candy-ledger/REQ-10"]
    assert untraced == ["candy-ledger/REQ-1"]


def test_untraced_requirements_are_listed_in_numeric_order() -> None:
    spec = spec_of((requirement(10), requirement(2), requirement(1)))

    assert requirement_findings(spec, [], spec_index([spec]))[1] == ["candy-ledger/REQ-1", "candy-ledger/REQ-2", "candy-ledger/REQ-10"]


def test_the_code_location_is_the_first_tagging_element_in_file_and_line_order() -> None:
    spec = spec_of((requirement(3),))
    elements = [
        tag("REQ-3", file="candy_ledger/routes.py", line=40),
        tag("REQ-3", file="candy_ledger/routes.py", line=12),
        tag("REQ-3", file="candy_ledger/models.py", line=90),
    ]

    ((finding,), _) = requirement_findings(spec, elements, spec_index([spec]))

    assert finding.code_location == Location(file="candy_ledger/models.py", line=90)


def test_requirements_without_declarations_only_ever_give_alive_findings_or_untraced_ids() -> None:
    spec = spec_of((requirement(1, criteria=(1, 2)), requirement(2)))

    findings, untraced = requirement_findings(spec, [tag("REQ-1.2")], spec_index([spec]))

    assert all(finding.status is Status.ALIVE for finding in findings)
    assert untraced == ["candy-ledger/REQ-2"]


def test_an_empty_spec_has_no_findings_and_no_untraced_requirements() -> None:
    spec = spec_of(())

    assert requirement_findings(spec, [], spec_index([spec])) == ([], [])


# Unattached comments in DEAD hints (3.8, Requirement 19.3)

SENTENCE = " A `# spec:` comment at candy_ledger/routes.py:17 is not attached to it: a blank line or other code separates it from the definition."


def unattached(definition: str | None, line: int = 17) -> ScanWarning:
    return ScanWarning(
        kind=WarningKind.UNATTACHED_COMMENT,
        message=f"Unattached spec comment at candy_ledger/routes.py:{line}: a blank line or other code separates it from the definition",
        location=Location(file="candy_ledger/routes.py", line=line),
        definition=definition,
    )


def dead_add_candy() -> Finding:
    (finding,) = dead_findings([Pairing(declaration=declaration(), element=None)])
    return finding


def test_the_dead_hint_gains_one_sentence_that_names_the_comment() -> None:
    finding = dead_add_candy()

    (updated,) = mention_unattached_comments([finding], [unattached("add_candy")])

    assert updated.hint == finding.hint + SENTENCE


def test_the_hint_stays_one_line_and_no_other_field_changes() -> None:
    finding = dead_add_candy()

    (updated,) = mention_unattached_comments([finding], [unattached("add_candy")])

    assert updated.hint is not None and "\n" not in updated.hint
    assert updated.model_dump(exclude={"hint"}) == finding.model_dump(exclude={"hint"})


def test_a_dead_finding_is_unchanged_when_no_warning_names_its_definition() -> None:
    finding = dead_add_candy()

    assert mention_unattached_comments([finding], [unattached("CandyLedger"), unattached(None, line=30)]) == [finding]
    assert mention_unattached_comments([finding], []) == [finding]


def test_the_first_warning_in_the_order_given_is_the_one_named() -> None:
    finding = dead_add_candy()

    (updated,) = mention_unattached_comments([finding], [unattached("add_candy", line=17), unattached("add_candy", line=30)])

    assert updated.hint == finding.hint + SENTENCE


def test_a_dead_method_is_matched_by_its_qualified_name() -> None:
    findings = dead_findings(
        [
            Pairing(declaration=class_declaration("add"), element=class_element()),
            Pairing(declaration=method_declaration("add"), element=None),
        ]
    )

    (updated,) = mention_unattached_comments(findings, [unattached("CandyLedger.add")])
    (unchanged,) = mention_unattached_comments(findings, [unattached("add")])

    assert updated.hint == findings[0].hint + SENTENCE
    assert unchanged == findings[0]


@pytest.mark.parametrize("status", [Status.ALIVE, Status.HAUNTED, Status.GHOST])
def test_findings_that_are_not_dead_are_never_changed(status: Status) -> None:
    finding = Finding(
        id="candy-ledger/REQ-2.1/add_candy",
        status=status,
        severity=Severity.NONE if status is Status.ALIVE else Severity.LOW,
        spec="candy-ledger" if status is not Status.GHOST else None,
        requirement_ids=("REQ-2.1",),
        subject="add_candy",
        kind=FindingKind.FUNCTION,
        code_location=Location(file="candy_ledger/routes.py", line=18),
        hint=None if status is Status.ALIVE else "A hint.",
    )

    assert mention_unattached_comments([finding], [unattached("add_candy")]) == [finding]


def test_findings_keep_their_order_and_only_the_matching_dead_finding_changes() -> None:
    add_candy = dead_add_candy()
    list_candies = dead_findings([Pairing(declaration=declaration(name="list_candies", line=60), element=None)])[0]

    updated = mention_unattached_comments([list_candies, add_candy], [unattached("add_candy")])

    assert updated[0] == list_candies
    assert updated[1].subject == "add_candy"
    assert updated[1].hint == add_candy.hint + SENTENCE

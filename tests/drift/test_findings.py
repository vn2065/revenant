import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from revenant.drift.findings import finding_id, highest_severity, paired_finding, severity_of
from revenant.models import (
    CodeElement,
    Difference,
    DifferenceKind,
    Finding,
    FunctionSignature,
    InterfaceDeclaration,
    Location,
    Pairing,
    Parameter,
    ParameterKind,
    Severity,
    SpecReference,
    Status,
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


@pytest.mark.parametrize("name", ["severity_of", "highest_severity", "finding_id", "paired_finding"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(FINDINGS_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {"severity_of": severity_of, "highest_severity": highest_severity, "finding_id": finding_id, "paired_finding": paired_finding}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)

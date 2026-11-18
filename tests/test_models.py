import ast
import json
import re
from enum import StrEnum
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import BaseModel, ValidationError

from revenant import models
from revenant.runtime import REQUIREMENTS_ATTRIBUTE
from revenant.models import (
    ClassShape,
    CodeElement,
    ContractKind,
    ContractTag,
    EnforcedCriterion,
    FindingKind,
    Criterion,
    Difference,
    DifferenceKind,
    Direction,
    ErrorKind,
    Finding,
    FixPlan,
    FixProposal,
    FunctionSignature,
    InterfaceDeclaration,
    Location,
    ModelField,
    ModelKind,
    ModelSchema,
    Pairing,
    Parameter,
    ParameterKind,
    Report,
    Requirement,
    ScanError,
    ScanResult,
    ScanWarning,
    Severity,
    SourceFile,
    Spec,
    SpecReference,
    Status,
    Summary,
    WarningKind,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
DESIGN_FILE = REPOSITORY_ROOT / ".kiro" / "specs" / "drift-detector-core" / "design.md"
MODELS_FILE = REPOSITORY_ROOT / "src" / "revenant" / "models.py"

MODEL_TYPES = [
    value
    for value in vars(models).values()
    if isinstance(value, type) and issubclass(value, BaseModel) and value.__module__ == models.__name__
]
ENUM_TYPES = [
    value
    for value in vars(models).values()
    if isinstance(value, type) and issubclass(value, StrEnum) and value.__module__ == models.__name__
]


# Conformance with the Interfaces section of design.md.


def design_classes() -> dict[str, ast.ClassDef]:
    text = DESIGN_FILE.read_text(encoding="utf-8").replace("\r\n", "\n")
    section = text.split("\n## Interfaces\n", 1)[1].split("\n## ", 1)[0]
    classes: dict[str, ast.ClassDef] = {}
    for block in re.findall(r"^```python\n(.*?)^```", section, re.MULTILINE | re.DOTALL):
        for node in ast.parse(block).body:
            if isinstance(node, ast.ClassDef):
                classes[node.name] = node
    return classes


def module_classes() -> dict[str, ast.ClassDef]:
    tree = ast.parse(MODELS_FILE.read_text(encoding="utf-8"))
    return {node.name: node for node in tree.body if isinstance(node, ast.ClassDef)}


def outline(node: ast.ClassDef) -> tuple[list[str], list[tuple[str, str, str | None]]]:
    """Bases plus the ordered fields or enum members, as source text. model_config is skipped."""
    members: list[tuple[str, str, str | None]] = []
    for statement in node.body:
        if isinstance(statement, ast.AnnAssign):
            value = None if statement.value is None else ast.unparse(statement.value)
            members.append((ast.unparse(statement.target), ast.unparse(statement.annotation), value))
        elif isinstance(statement, ast.Assign):
            targets = [ast.unparse(target) for target in statement.targets]
            if targets != ["model_config"]:
                members.append((", ".join(targets), "", ast.unparse(statement.value)))
    return [ast.unparse(base) for base in node.bases], members


DESIGN_CLASSES = design_classes()
MODULE_CLASSES = module_classes()


def test_design_declares_every_model_and_enum() -> None:
    assert len(DESIGN_CLASSES) == 35
    assert set(MODULE_CLASSES) == set(DESIGN_CLASSES)


@pytest.mark.parametrize("class_name", sorted(DESIGN_CLASSES))
def test_class_matches_its_design_declaration(class_name: str) -> None:
    assert outline(MODULE_CLASSES[class_name]) == outline(DESIGN_CLASSES[class_name])


def test_module_defines_exactly_the_declared_types() -> None:
    assert {model.__name__ for model in MODEL_TYPES} | {enum.__name__ for enum in ENUM_TYPES} == set(DESIGN_CLASSES)


# Tags: each class carries the IDs of its design block's `Implements:` line.


def design_requirement_ids_by_class() -> dict[str, tuple[str, ...]]:
    lines = DESIGN_FILE.read_text(encoding="utf-8").replace("\r\n", "\n").split("\n")
    index = lines.index("## Interfaces") + 1
    pending: tuple[str, ...] = ()
    ids_by_class: dict[str, tuple[str, ...]] = {}
    while not lines[index].startswith("## "):
        line = lines[index]
        if line.startswith("Implements:"):
            pending = tuple(part.strip() for part in line.removeprefix("Implements:").split(","))
        elif line == "```python":
            end = lines.index("```", index + 1)
            for node in ast.parse("\n".join(lines[index + 1 : end])).body:
                if isinstance(node, ast.ClassDef):
                    ids_by_class[node.name] = pending
            index = end
        index += 1
    return ids_by_class


DESIGN_REQUIREMENT_IDS = design_requirement_ids_by_class()


def expected_tag(class_name: str) -> tuple[str, ...]:
    return tuple(f"drift-detector-core/{requirement_id}" for requirement_id in DESIGN_REQUIREMENT_IDS[class_name])


@pytest.mark.parametrize("class_name", sorted(DESIGN_CLASSES))
def test_class_records_its_design_requirement_ids(class_name: str) -> None:
    assert expected_tag(class_name)
    assert vars(getattr(models, class_name)).get(REQUIREMENTS_ATTRIBUTE) == expected_tag(class_name)


@pytest.mark.parametrize("class_name", sorted(DESIGN_CLASSES))
def test_class_tag_is_a_single_implements_call_with_string_literals(class_name: str) -> None:
    decorators = MODULE_CLASSES[class_name].decorator_list

    assert len(decorators) == 1
    call = decorators[0]
    assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "implements"
    assert not call.keywords
    assert all(isinstance(argument, ast.Constant) and isinstance(argument.value, str) for argument in call.args)
    assert tuple(argument.value for argument in call.args) == expected_tag(class_name)  # type: ignore[attr-defined]


# Configuration: frozen, unknown fields forbidden, direct BaseModel subclasses.


@pytest.mark.parametrize("model", MODEL_TYPES, ids=lambda model: model.__name__)
def test_every_model_is_frozen_and_forbids_unknown_fields(model: type[BaseModel]) -> None:
    assert model.model_config.get("frozen") is True
    assert model.model_config.get("extra") == "forbid"
    assert model.__bases__ == (BaseModel,)


def test_assigning_to_a_field_is_rejected() -> None:
    location = Location(file="a.py", line=1)

    with pytest.raises(ValidationError, match="frozen"):
        location.line = 2  # type: ignore[misc]


def test_unknown_field_is_rejected() -> None:
    with pytest.raises(ValidationError, match="extra"):
        Location(file="a.py", line=1, column=4)  # type: ignore[call-arg]


def test_missing_required_field_is_rejected() -> None:
    with pytest.raises(ValidationError, match="tool_version"):
        Report(summary=Summary())  # type: ignore[call-arg]


def test_wrong_type_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Location(file="a.py", line="first")  # type: ignore[arg-type]


def test_lists_are_stored_as_tuples() -> None:
    declaration = InterfaceDeclaration(
        spec="candy-ledger",
        requirement_ids=["REQ-1", "REQ-1.2"],  # type: ignore[arg-type]
        qualified_name="add_candy",
        shape=FunctionSignature(name="add_candy", parameters=[Parameter(name="count", kind="positional_or_keyword")]),  # type: ignore[arg-type,list-item]
        location=Location(file=".kiro/specs/candy-ledger/design.md", line=10),
        block_first_line=9,
        block_last_line=12,
    )

    assert declaration.requirement_ids == ("REQ-1", "REQ-1.2")
    assert isinstance(declaration.shape, FunctionSignature)
    assert isinstance(declaration.shape.parameters, tuple)
    assert declaration.shape.parameters[0].kind is ParameterKind.POSITIONAL_OR_KEYWORD


def test_equal_models_are_hashable_and_equal() -> None:
    first = Finding(id="a", status=Status.ALIVE, severity=Severity.NONE, subject="f", kind=FindingKind.FUNCTION)
    second = Finding(id="a", status="ALIVE", severity="none", subject="f", kind="function")  # type: ignore[arg-type]

    assert first == second
    assert hash(first) == hash(second)
    assert len({first, second}) == 1


def test_function_and_class_shapes_with_the_same_name_are_not_equal() -> None:
    assert FunctionSignature(name="Candy") != ClassShape(name="Candy")


# Vocabulary and serialisation.


def test_status_is_exactly_the_four_status_words() -> None:
    assert [status.value for status in Status] == ["ALIVE", "HAUNTED", "DEAD", "GHOST"]
    assert "UNTRACED" not in Status.__members__


def test_severity_levels() -> None:
    assert [severity.value for severity in Severity] == ["high", "medium", "low", "none"]


@pytest.mark.parametrize("enum", ENUM_TYPES, ids=lambda enum: enum.__name__)
def test_enum_values_are_their_own_strings(enum: type[StrEnum]) -> None:
    for member in enum:
        assert str(member) == member.value
        assert enum(member.value) is member


def test_status_words_serialise_as_plain_strings() -> None:
    finding = Finding(
        id="candy-ledger/REQ-2.1/add_candy",
        status=Status.HAUNTED,
        severity=Severity.LOW,
        subject="add_candy",
        kind=FindingKind.FUNCTION,
        differences=(Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="count", spec_value="1", code_value="10"),),
        fixes=(FixProposal(finding_id="candy-ledger/REQ-2.1/add_candy", direction=Direction.CODE, target_file="app.py", diff=""),),
    )

    data = json.loads(finding.model_dump_json())

    assert data["status"] == "HAUNTED"
    assert data["severity"] == "low"
    assert data["differences"][0]["kind"] == "parameter_default"
    assert data["fixes"][0]["direction"] == "code"


def test_unknown_status_word_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Finding(id="a", status="UNDEAD", severity="none", subject="f", kind="function")  # type: ignore[arg-type]


@pytest.mark.parametrize("model", MODEL_TYPES, ids=lambda model: model.__name__)
def test_json_keys_follow_declaration_order(model: type[BaseModel]) -> None:
    sample = SAMPLES[model]

    assert list(json.loads(sample.model_dump_json())) == list(model.model_fields)


@pytest.mark.parametrize("model", MODEL_TYPES, ids=lambda model: model.__name__)
def test_every_model_round_trips_through_json(model: type[BaseModel]) -> None:
    sample = SAMPLES[model]
    restored = model.model_validate_json(sample.model_dump_json())

    assert restored == sample
    assert restored.model_dump_json() == sample.model_dump_json()


@pytest.mark.parametrize(
    "shape",
    [
        FunctionSignature(name="add_candy"),
        ClassShape(name="Candy", data_model=ModelSchema(kind=ModelKind.PYDANTIC)),
        ClassShape(name="CandyLedger", methods=(FunctionSignature(name="add"),)),
    ],
    ids=["function", "model", "class"],
)
def test_shape_union_keeps_its_type_through_json(shape: FunctionSignature | ClassShape) -> None:
    element = CodeElement(file="app.py", qualified_name=shape.name, shape=shape, location=Location(file="app.py", line=3))

    restored = CodeElement.model_validate_json(element.model_dump_json())

    assert type(restored.shape) is type(shape)
    assert restored == element


def test_shape_union_picks_class_shape_from_a_plain_dictionary() -> None:
    element = CodeElement.model_validate(
        {
            "file": "app.py",
            "qualified_name": "Candy",
            "shape": {"name": "Candy", "data_model": None, "methods": []},
            "location": {"file": "app.py", "line": 3},
        }
    )

    assert isinstance(element.shape, ClassShape)


# Samples: one fully populated instance of every model.

LOCATION = Location(file="candy_ledger/routes.py", line=18)
SIGNATURE = FunctionSignature(
    name="add_candy",
    parameters=(
        Parameter(name="name", kind=ParameterKind.POSITIONAL_OR_KEYWORD, annotation="str"),
        Parameter(name="count", kind=ParameterKind.KEYWORD_ONLY, annotation="int", default="1"),
    ),
    return_annotation="Candy",
    is_async=True,
)
CLASS_SHAPE = ClassShape(
    name="Candy",
    data_model=ModelSchema(
        kind=ModelKind.PYDANTIC,
        fields=(ModelField(name="tags", annotation="list[str]", required=False, default_factory="list"),),
    ),
    methods=(SIGNATURE,),
)
DECLARATION = InterfaceDeclaration(
    spec="candy-ledger",
    requirement_ids=("REQ-2", "REQ-2.1"),
    qualified_name="add_candy",
    shape=SIGNATURE,
    location=Location(file=".kiro/specs/candy-ledger/design.md", line=41),
    block_first_line=40,
    block_last_line=44,
)
ELEMENT = CodeElement(
    file="candy_ledger/routes.py",
    qualified_name="add_candy",
    shape=SIGNATURE,
    references=(SpecReference(spec="candy-ledger", requirement_id="REQ-2.1", location=LOCATION),),
    location=LOCATION,
)
PROPOSAL = FixProposal(
    finding_id="candy-ledger/REQ-2.1/add_candy",
    direction=Direction.SPEC,
    target_file=".kiro/specs/candy-ledger/design.md",
    diff="--- a/x\n+++ b/x\n",
    notes=("Callers may still use the old name.",),
)
FINDING = Finding(
    id="candy-ledger/REQ-2.1/add_candy",
    status=Status.HAUNTED,
    severity=Severity.HIGH,
    spec="candy-ledger",
    requirement_ids=("REQ-2.1",),
    subject="add_candy",
    kind=FindingKind.FUNCTION,
    spec_location=DECLARATION.location,
    code_location=LOCATION,
    differences=(Difference(kind=DifferenceKind.NAME, subject="add_candy", spec_value="add_candy", code_value="add_candies"),),
    hint="A hint.",
    fixes=(PROPOSAL,),
)
WARNING = ScanWarning(
    kind=WarningKind.UNATTACHED_COMMENT,
    message="Unattached spec comment at candy_ledger/routes.py:18: a blank line or other code separates it from the definition",
    location=LOCATION,
    definition="add_candy",
)
REPORT = Report(
    tool_version="0.1.0",
    summary=Summary(alive=3, haunted=1, untraced=1, untraced_requirements=("candy-ledger/REQ-5",)),
    findings=(FINDING,),
    errors=(ScanError(kind=ErrorKind.TAG, message="Malformed ID.", location=LOCATION),),
    warnings=(WARNING,),
)
PLAN = FixPlan(proposal=PROPOSAL, patched_text="text\n", base_sha256="0" * 64)

SAMPLES: dict[type[BaseModel], BaseModel] = {
    Parameter: SIGNATURE.parameters[1],
    FunctionSignature: SIGNATURE,
    ModelField: CLASS_SHAPE.data_model.fields[0],  # type: ignore[union-attr]
    ModelSchema: CLASS_SHAPE.data_model,  # type: ignore[dict-item]
    ClassShape: CLASS_SHAPE,
    Location: LOCATION,
    Criterion: Criterion(number=2, text="WHEN x, THE y SHALL z.", location=LOCATION),
    Requirement: Requirement(
        number=2,
        title="Add candy",
        user_story="As a ...",
        criteria=(Criterion(number=1, text="THE y SHALL z.", location=LOCATION),),
        location=LOCATION,
    ),
    InterfaceDeclaration: DECLARATION,
    Spec: Spec(name="candy-ledger", requirements=(), interfaces=(DECLARATION,)),
    SpecReference: ELEMENT.references[0],
    ContractTag: ContractTag(kind=ContractKind.ENSURES, reference=ELEMENT.references[0]),
    EnforcedCriterion: EnforcedCriterion(requirement_id="candy-ledger/REQ-3.1", kind=ContractKind.ENSURES, subject="eat_candy", location=LOCATION),
    CodeElement: ELEMENT,
    Difference: FINDING.differences[0],
    FixProposal: PROPOSAL,
    Finding: FINDING,
    ScanError: REPORT.errors[0],
    ScanWarning: WARNING,
    Summary: REPORT.summary,
    Report: REPORT,
    SourceFile: SourceFile(path="candy_ledger/routes.py", text="x = 1\n", newline="\r\n", has_bom=True),
    Pairing: Pairing(declaration=DECLARATION, element=ELEMENT),
    FixPlan: PLAN,
    ScanResult: ScanResult(report=REPORT, fix_plans=(PLAN,)),
}


def test_every_model_has_a_sample() -> None:
    assert set(SAMPLES) == set(MODEL_TYPES)


# Property tests: generated models survive a JSON round trip unchanged.

identifiers = st.from_regex(r"[A-Za-z_][A-Za-z0-9_]{0,15}", fullmatch=True)
optional_text = st.none() | st.text(max_size=30)
requirement_ids = st.from_regex(r"REQ-[0-9]{1,2}(\.[0-9]{1,2})?", fullmatch=True)
locations = st.builds(Location, file=st.text(min_size=1, max_size=40), line=st.integers(min_value=1, max_value=100_000))


def tuples_of(strategy: st.SearchStrategy, max_size: int) -> st.SearchStrategy:
    return st.lists(strategy, max_size=max_size).map(tuple)


parameters = st.builds(
    Parameter,
    name=identifiers,
    kind=st.sampled_from(ParameterKind),
    annotation=optional_text,
    default=optional_text,
)
signatures = st.builds(
    FunctionSignature,
    name=identifiers,
    parameters=tuples_of(parameters, 5),
    return_annotation=optional_text,
    is_async=st.booleans(),
)
model_fields = st.builds(
    ModelField,
    name=identifiers,
    annotation=optional_text,
    required=st.booleans(),
    default=optional_text,
    default_factory=optional_text,
)
class_shapes = st.builds(
    ClassShape,
    name=identifiers,
    data_model=st.none() | st.builds(ModelSchema, kind=st.sampled_from(ModelKind), fields=tuples_of(model_fields, 5)),
    methods=tuples_of(signatures, 3),
)
shapes = signatures | class_shapes
findings = st.builds(
    Finding,
    id=st.text(min_size=1, max_size=60),
    status=st.sampled_from(Status),
    severity=st.sampled_from(Severity),
    spec=st.none() | identifiers,
    requirement_ids=tuples_of(requirement_ids, 3),
    subject=identifiers,
    spec_location=st.none() | locations,
    code_location=st.none() | locations,
    differences=tuples_of(
        st.builds(Difference, kind=st.sampled_from(DifferenceKind), subject=identifiers, spec_value=optional_text, code_value=optional_text),
        4,
    ),
    hint=optional_text,
    fixes=tuples_of(
        st.builds(
            FixProposal,
            finding_id=st.text(min_size=1, max_size=60),
            direction=st.sampled_from(Direction),
            target_file=st.text(min_size=1, max_size=40),
            diff=st.text(max_size=200),
            notes=tuples_of(st.text(max_size=40), 3),
        ),
        2,
    ),
)
scan_warnings = st.builds(
    ScanWarning,
    kind=st.sampled_from(WarningKind),
    message=st.text(max_size=80),
    location=locations,
    definition=optional_text,
)
reports = st.builds(
    Report,
    schema_version=st.just("1"),
    tool_version=st.text(min_size=1, max_size=10),
    summary=st.builds(
        Summary,
        alive=st.integers(min_value=0, max_value=1000),
        haunted=st.integers(min_value=0, max_value=1000),
        dead=st.integers(min_value=0, max_value=1000),
        ghost=st.integers(min_value=0, max_value=1000),
        untraced=st.integers(min_value=0, max_value=1000),
        untraced_requirements=tuples_of(requirement_ids, 4),
    ),
    findings=tuples_of(findings, 4),
    errors=tuples_of(st.builds(ScanError, kind=st.sampled_from(ErrorKind), message=st.text(max_size=80), location=st.none() | locations), 3),
    warnings=tuples_of(scan_warnings, 3),
)
declarations = st.builds(
    InterfaceDeclaration,
    spec=identifiers,
    requirement_ids=tuples_of(requirement_ids, 3),
    qualified_name=identifiers,
    shape=shapes,
    location=locations,
    block_first_line=st.integers(min_value=1, max_value=10_000),
    block_last_line=st.integers(min_value=1, max_value=10_000),
)
elements = st.builds(
    CodeElement,
    file=st.text(min_size=1, max_size=40),
    qualified_name=identifiers,
    shape=shapes,
    references=tuples_of(st.builds(SpecReference, spec=st.none() | identifiers, requirement_id=requirement_ids, location=locations), 3),
    location=locations,
)


@settings(deadline=None)
@given(st.one_of(reports, declarations, elements, st.builds(Pairing, declaration=declarations, element=st.none() | elements)))
def test_generated_models_round_trip_through_json(model: BaseModel) -> None:
    serialised = model.model_dump_json()
    restored = type(model).model_validate_json(serialised)

    assert restored == model
    assert restored.model_dump_json() == serialised
    if not isinstance(model, models.Report):  # Report holds a dict of titles, and a dict is not hashable
        assert hash(restored) == hash(model)

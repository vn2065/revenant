"""Shared Pydantic models for Revenant.

Every model here is declared in the Interfaces section of
`.kiro/specs/drift-detector-core/design.md`, with the same field order, annotations and
defaults. Each class is tagged with the requirement IDs of its `Implements:` line there.
`tests/test_models.py` checks that the two stay in step.

Conventions:

- Every model is frozen and forbids unknown fields (`MODEL_CONFIG`). Frozen models with
  tuple fields are immutable and hashable. Forbidding unknown fields also lets JSON
  validation tell a `FunctionSignature` from a `ClassShape` in the `shape` unions.
- Every model subclasses `BaseModel` directly, so that Revenant recognises it as a
  Pydantic model when it scans its own code.
- Collections are tuples. Field order is the JSON key order, which keeps reports
  byte-identical for identical input.
"""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from revenant.runtime import implements

MODEL_CONFIG = ConfigDict(frozen=True, extra="forbid")


# Status vocabulary and severities.


@implements("drift-detector-core/REQ-10.1", "drift-detector-core/REQ-14.5")
class Status(StrEnum):
    ALIVE = "ALIVE"
    HAUNTED = "HAUNTED"
    DEAD = "DEAD"
    GHOST = "GHOST"


@implements("drift-detector-core/REQ-10.1", "drift-detector-core/REQ-14.5")
class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"


@implements("drift-detector-core/REQ-20.1")
class FindingKind(StrEnum):
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    MODEL = "model"
    REQUIREMENT = "requirement"


# Difference kinds, which fix severity.


@implements("drift-detector-core/REQ-10.4", "drift-detector-core/REQ-10.5")
class DifferenceKind(StrEnum):
    NAME = "name"
    PARAMETER_MISSING_IN_CODE = "parameter_missing_in_code"
    PARAMETER_EXTRA_IN_CODE = "parameter_extra_in_code"
    PARAMETER_NAME = "parameter_name"
    PARAMETER_KIND = "parameter_kind"
    PARAMETER_OPTIONALITY = "parameter_optionality"
    PARAMETER_ANNOTATION = "parameter_annotation"
    PARAMETER_DEFAULT = "parameter_default"
    RETURN_ANNOTATION = "return_annotation"
    FIELD_MISSING_IN_CODE = "field_missing_in_code"
    FIELD_EXTRA_IN_CODE = "field_extra_in_code"
    FIELD_OPTIONALITY = "field_optionality"
    FIELD_ANNOTATION = "field_annotation"
    FIELD_DEFAULT = "field_default"
    FIELD_DEFAULT_FACTORY = "field_default_factory"


# Shapes shared by the spec side and the code side. They carry no location, so that
# round-trip equality compares shape only.


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
class ParameterKind(StrEnum):
    POSITIONAL_ONLY = "positional_only"
    POSITIONAL_OR_KEYWORD = "positional_or_keyword"
    VAR_POSITIONAL = "var_positional"
    KEYWORD_ONLY = "keyword_only"
    VAR_KEYWORD = "var_keyword"


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
class Parameter(BaseModel):
    model_config = MODEL_CONFIG

    name: str
    kind: ParameterKind
    annotation: str | None = None
    default: str | None = None


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
class FunctionSignature(BaseModel):
    model_config = MODEL_CONFIG

    name: str
    parameters: tuple[Parameter, ...] = ()
    return_annotation: str | None = None
    is_async: bool = False


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
class ModelKind(StrEnum):
    PYDANTIC = "pydantic"
    DATACLASS = "dataclass"


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
class ModelField(BaseModel):
    model_config = MODEL_CONFIG

    name: str
    annotation: str | None = None
    required: bool = True
    default: str | None = None
    default_factory: str | None = None


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
class ModelSchema(BaseModel):
    model_config = MODEL_CONFIG

    kind: ModelKind
    fields: tuple[ModelField, ...] = ()


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
class ClassShape(BaseModel):
    model_config = MODEL_CONFIG

    name: str
    data_model: ModelSchema | None = None
    methods: tuple[FunctionSignature, ...] = ()


# Spec model.


@implements("drift-detector-core/REQ-1.4", "drift-detector-core/REQ-2.4")
class Location(BaseModel):
    model_config = MODEL_CONFIG

    file: str
    line: int


@implements("drift-detector-core/REQ-1.4", "drift-detector-core/REQ-2.4")
class Criterion(BaseModel):
    model_config = MODEL_CONFIG

    number: int
    text: str
    location: Location


@implements("drift-detector-core/REQ-1.4", "drift-detector-core/REQ-2.4")
class Requirement(BaseModel):
    model_config = MODEL_CONFIG

    number: int
    title: str | None = None
    user_story: str | None = None
    criteria: tuple[Criterion, ...] = ()
    location: Location


@implements("drift-detector-core/REQ-1.4", "drift-detector-core/REQ-2.4")
class InterfaceDeclaration(BaseModel):
    model_config = MODEL_CONFIG

    spec: str
    requirement_ids: tuple[str, ...]
    qualified_name: str
    shape: FunctionSignature | ClassShape
    location: Location
    block_first_line: int
    block_last_line: int


@implements("drift-detector-core/REQ-1.4", "drift-detector-core/REQ-2.4")
class Spec(BaseModel):
    model_config = MODEL_CONFIG

    name: str
    requirements: tuple[Requirement, ...] = ()
    interfaces: tuple[InterfaceDeclaration, ...] = ()


# Code model.


@implements("drift-detector-core/REQ-3.5", "drift-detector-core/REQ-3.6", "drift-detector-core/REQ-4.4")
class SpecReference(BaseModel):
    model_config = MODEL_CONFIG

    spec: str | None = None
    requirement_id: str
    location: Location


@implements("drift-detector-core/REQ-22.1")
class ContractKind(StrEnum):
    REQUIRES = "requires"
    ENSURES = "ensures"


@implements("drift-detector-core/REQ-22.1")
class ContractTag(BaseModel):
    model_config = MODEL_CONFIG

    kind: ContractKind
    reference: SpecReference


@implements("drift-detector-core/REQ-3.5", "drift-detector-core/REQ-3.6", "drift-detector-core/REQ-4.4")
class CodeElement(BaseModel):
    model_config = MODEL_CONFIG

    file: str
    qualified_name: str
    shape: FunctionSignature | ClassShape
    references: tuple[SpecReference, ...] = ()
    location: Location
    contracts: tuple[ContractTag, ...] = ()


# Findings and fix proposals.


@implements(
    "drift-detector-core/REQ-10.1",
    "drift-detector-core/REQ-10.7",
    "drift-detector-core/REQ-11.1",
    "drift-detector-core/REQ-11.3",
)
class Direction(StrEnum):
    SPEC = "spec"
    CODE = "code"


@implements(
    "drift-detector-core/REQ-10.1",
    "drift-detector-core/REQ-10.7",
    "drift-detector-core/REQ-11.1",
    "drift-detector-core/REQ-11.3",
)
class Difference(BaseModel):
    model_config = MODEL_CONFIG

    kind: DifferenceKind
    subject: str
    spec_value: str | None = None
    code_value: str | None = None


@implements(
    "drift-detector-core/REQ-10.1",
    "drift-detector-core/REQ-10.7",
    "drift-detector-core/REQ-11.1",
    "drift-detector-core/REQ-11.3",
)
class FixProposal(BaseModel):
    model_config = MODEL_CONFIG

    finding_id: str
    direction: Direction
    target_file: str
    diff: str
    notes: tuple[str, ...] = ()


@implements(
    "drift-detector-core/REQ-10.1",
    "drift-detector-core/REQ-10.7",
    "drift-detector-core/REQ-11.1",
    "drift-detector-core/REQ-11.3",
    "drift-detector-core/REQ-20.3",
)
class Finding(BaseModel):
    model_config = MODEL_CONFIG

    id: str
    status: Status
    severity: Severity
    spec: str | None = None
    requirement_ids: tuple[str, ...] = ()
    subject: str
    kind: FindingKind
    spec_location: Location | None = None
    code_location: Location | None = None
    differences: tuple[Difference, ...] = ()
    hint: str | None = None
    fixes: tuple[FixProposal, ...] = ()


# Report.


@implements("drift-detector-core/REQ-14.2", "drift-detector-core/REQ-13.8")
class ErrorKind(StrEnum):
    DISCOVERY = "discovery"
    ENCODING = "encoding"
    SPEC_SYNTAX = "spec_syntax"
    DESIGN_SYNTAX = "design_syntax"
    PYTHON_SYNTAX = "python_syntax"
    TAG = "tag"
    AMBIGUOUS_REFERENCE = "ambiguous_reference"
    INTERNAL = "internal"


@implements("drift-detector-core/REQ-14.2", "drift-detector-core/REQ-13.8")
class ScanError(BaseModel):
    model_config = MODEL_CONFIG

    kind: ErrorKind
    message: str
    location: Location | None = None


@implements("drift-detector-core/REQ-19.1", "drift-detector-core/REQ-19.6")
class WarningKind(StrEnum):
    UNATTACHED_COMMENT = "unattached_comment"
    TRAILING_COMMENT = "trailing_comment"


@implements("drift-detector-core/REQ-19.1", "drift-detector-core/REQ-19.2")
class ScanWarning(BaseModel):
    model_config = MODEL_CONFIG

    kind: WarningKind
    message: str
    location: Location
    definition: str | None = None


@implements("drift-detector-core/REQ-14.2", "drift-detector-core/REQ-13.8")
class Summary(BaseModel):
    model_config = MODEL_CONFIG

    alive: int = 0
    haunted: int = 0
    dead: int = 0
    ghost: int = 0
    untraced: int = 0
    untraced_requirements: tuple[str, ...] = ()


@implements("drift-detector-core/REQ-22.2")
class EnforcedCriterion(BaseModel):
    model_config = MODEL_CONFIG

    requirement_id: str
    kind: ContractKind
    subject: str
    location: Location


@implements("drift-detector-core/REQ-14.2", "drift-detector-core/REQ-13.8", "drift-detector-core/REQ-21.1", "drift-detector-core/REQ-22.2")
class Report(BaseModel):
    model_config = MODEL_CONFIG

    schema_version: str = "1"
    tool_version: str
    summary: Summary
    requirement_titles: dict[str, str] = Field(default_factory=dict)
    findings: tuple[Finding, ...] = ()
    errors: tuple[ScanError, ...] = ()
    warnings: tuple[ScanWarning, ...] = ()
    enforced: tuple[EnforcedCriterion, ...] = ()


# Project reading.


@implements(
    "drift-detector-core/REQ-4.1",
    "drift-detector-core/REQ-4.2",
    "drift-detector-core/REQ-4.7",
    "drift-detector-core/REQ-15.1",
)
class SourceFile(BaseModel):
    model_config = MODEL_CONFIG

    path: str
    text: str
    newline: str = "\n"
    has_bom: bool = False


# Pairing.


@implements(
    "drift-detector-core/REQ-5.1",
    "drift-detector-core/REQ-5.6",
    "drift-detector-core/REQ-6.1",
    "drift-detector-core/REQ-7.3",
)
class Pairing(BaseModel):
    model_config = MODEL_CONFIG

    declaration: InterfaceDeclaration
    element: CodeElement | None = None


# Fixes.


@implements(
    "drift-detector-core/REQ-11.1",
    "drift-detector-core/REQ-11.2",
    "drift-detector-core/REQ-12.3",
    "drift-detector-core/REQ-12.4",
)
class FixPlan(BaseModel):
    model_config = MODEL_CONFIG

    proposal: FixProposal
    patched_text: str
    base_sha256: str


# Engine.


@implements("drift-detector-core/REQ-13.1", "drift-detector-core/REQ-12.2")
class ScanResult(BaseModel):
    model_config = MODEL_CONFIG

    report: Report
    fix_plans: tuple[FixPlan, ...] = ()

import ast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.declarations import extract_class, extract_signature, parse_python
from revenant.code_scanner.rendering import render_class, render_signature
from revenant.code_scanner.tags import definition_tags, read_comment_tags, read_implements_imports
from revenant.drift.comparison import compare_shapes
from revenant.fixes import proposals
from revenant.fixes.proposals import RENAME_NOTE, FixError, FixUnavailable, code_fix_plan
from revenant.fixes.source_patching import content_sha256
from revenant.models import (
    ClassShape,
    CodeElement,
    Difference,
    DifferenceKind,
    Direction,
    Finding,
    FixPlan,
    FunctionSignature,
    InterfaceDeclaration,
    Location,
    ModelField,
    ModelKind,
    ModelSchema,
    Pairing,
    Parameter,
    ParameterKind,
    SourceFile,
    Status,
    Severity,
)

CODE_PATH = "candy-ledger/routes.py"
DESIGN_PATH = ".kiro/specs/candy-ledger/design.md"
FINDING_ID = "candy-ledger/REQ-1/candy"
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

# Cases for every difference kind: (declared source, code source, qualified name of the code element).
KIND_CASES = [
    ("def add_item(name: str) -> None: ...", "def add(name: str) -> None:\n    return None\n", None),
    ("def f(a: int, b: int) -> None: ...", "def f(a: int) -> None:\n    return None\n", None),
    ("def f(a: int) -> None: ...", "def f(a: int, b: int) -> None:\n    return None\n", None),
    ("def f(a: int) -> None: ...", "def f(b: int) -> None:\n    return None\n", None),
    ("def f(a: int, *, b: int) -> None: ...", "def f(a: int, b: int) -> None:\n    return None\n", None),
    ("def f(a: int = 1) -> None: ...", "def f(a: int) -> None:\n    return None\n", None),
    ("def f(a: int) -> None: ...", "def f(a: str) -> None:\n    return None\n", None),
    ("def f(a: int = 1) -> None: ...", "def f(a: int = 2) -> None:\n    return None\n", None),
    ("def f(a: int) -> int: ...", "def f(a: int) -> str:\n    return ''\n", None),
    ("class Book: ...", "class Ledger:\n    pass\n", None),
    ("class Candy(BaseModel):\n    name: str\n    count: int = 1\n", "class Candy(BaseModel):\n    name: str\n", None),
    ("class Candy(BaseModel):\n    name: str\n", "class Candy(BaseModel):\n    name: str\n    extra: int = 0\n", None),
    ("class Candy(BaseModel):\n    count: int = 1\n", "class Candy(BaseModel):\n    count: int\n", None),
    ("class Candy(BaseModel):\n    name: str\n", "class Candy(BaseModel):\n    name: int\n", None),
    ("class Candy(BaseModel):\n    count: int = 1\n", "class Candy(BaseModel):\n    count: int = 2\n", None),
    (
        "class Candy(BaseModel):\n    tags: list[str] = Field(default_factory=list)\n",
        "class Candy(BaseModel):\n    tags: list[str] = Field(default_factory=dict)\n",
        None,
    ),
]


def top_level_node(text: str) -> ast.stmt:
    return next(statement for statement in parse_python(text).body if isinstance(statement, DEFINITIONS))


def element_node(text: str, qualified_name: str | None) -> ast.stmt:
    """Return the definition named by `qualified_name` (`Class.method`), or the first top-level definition."""
    if qualified_name is None:
        return top_level_node(text)
    class_name, method_name = qualified_name.split(".")
    class_node = next(statement for statement in parse_python(text).body if isinstance(statement, ast.ClassDef) and statement.name == class_name)
    return next(statement for statement in class_node.body if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)) and statement.name == method_name)


def shape_of_node(node: ast.stmt) -> FunctionSignature | ClassShape:
    if isinstance(node, ast.ClassDef):
        return extract_class(node)
    assert isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    return extract_signature(node)


def shape(source: str) -> FunctionSignature | ClassShape:
    return shape_of_node(top_level_node(source))


def plan_for(
    declared: FunctionSignature | ClassShape,
    code_text: str,
    qualified_name: str | None = None,
    has_bom: bool = False,
) -> FixPlan:
    """Build the code plan for a HAUNTED finding whose declaration is `declared` and whose code is `code_text`."""
    node = element_node(code_text, qualified_name)
    code_shape = shape_of_node(node)
    element_name = qualified_name or node.name
    declaration = InterfaceDeclaration(
        spec="candy-ledger",
        requirement_ids=("REQ-1.1",),
        qualified_name=declared.name if qualified_name is None else qualified_name,
        shape=declared,
        location=Location(file=DESIGN_PATH, line=3),
        block_first_line=3,
        block_last_line=5,
    )
    element = CodeElement(
        file=CODE_PATH,
        qualified_name=element_name,
        shape=code_shape,
        location=Location(file=CODE_PATH, line=node.lineno),
    )
    finding = Finding(
        id=FINDING_ID,
        status=Status.HAUNTED,
        severity=Severity.HIGH,
        subject=element_name,
        differences=tuple(compare_shapes(declared, code_shape)),
    )
    return code_fix_plan(
        finding,
        Pairing(declaration=declaration, element=element),
        SourceFile(path=CODE_PATH, text=code_text, has_bom=has_bom),
    )


def tag_references(text: str, name: str) -> list[tuple[str | None, str]]:
    node = next(statement for statement in parse_python(text).body if isinstance(statement, DEFINITIONS) and statement.name == name)
    tags = definition_tags(node, read_implements_imports(parse_python(text)), read_comment_tags(text, CODE_PATH), CODE_PATH)
    return [(reference.spec, reference.requirement_id) for reference in tags.references]


# Each difference kind gets a verified plan (11.1, 11.2)


@pytest.mark.parametrize(("declared_source", "code_source", "qualified_name"), KIND_CASES)
def test_each_case_gets_a_plan_that_extracts_equal_to_the_declaration(declared_source: str, code_source: str, qualified_name: str | None) -> None:
    declared = shape(declared_source)

    plan = plan_for(declared, code_source, qualified_name)

    assert compare_shapes(declared, shape_of_node(element_node(plan.patched_text, qualified_name))) == []


def test_the_cases_cover_every_difference_kind() -> None:
    kinds: set[DifferenceKind] = set()
    for declared_source, code_source, qualified_name in KIND_CASES:
        code_shape = shape_of_node(element_node(code_source, qualified_name))
        kinds.update(difference.kind for difference in compare_shapes(shape(declared_source), code_shape))

    assert kinds == set(DifferenceKind)


def test_a_rename_of_a_function_adds_the_rename_note() -> None:
    plan = plan_for(shape("def add_item(name: str) -> None: ..."), "def add(name: str) -> None:\n    return None\n")

    assert plan.proposal.notes == (RENAME_NOTE,)


def test_a_rename_of_a_class_adds_the_rename_note() -> None:
    plan = plan_for(shape("class Book: ..."), "class Ledger:\n    pass\n")

    assert plan.patched_text == "class Book:\n    pass\n"
    assert plan.proposal.notes == (RENAME_NOTE,)


def test_a_rename_of_a_parameter_adds_the_rename_note() -> None:
    plan = plan_for(shape("def f(a: int) -> None: ..."), "def f(b: int) -> None:\n    return None\n")

    assert plan.proposal.notes == (RENAME_NOTE,)


def test_a_removed_parameter_adds_the_rename_note() -> None:
    plan = plan_for(shape("def f(a: int) -> None: ..."), "def f(a: int, b: int) -> None:\n    return None\n")

    assert plan.patched_text == "def f(a: int) -> None:\n    return None\n"
    assert plan.proposal.notes == (RENAME_NOTE,)


def test_an_added_parameter_adds_no_note() -> None:
    plan = plan_for(shape("def f(a: int, b: int) -> None: ..."), "def f(a: int) -> None:\n    return None\n")

    assert plan.proposal.notes == ()


def test_a_name_that_the_code_does_not_define_gets_a_note() -> None:
    plan = plan_for(shape("def f(a: Candy) -> None: ..."), "def f(a: int) -> None:\n    return None\n")

    assert plan.proposal.notes == ("The patched code uses `Candy`, which this module neither defines nor imports.",)


def test_a_name_the_code_imports_adds_no_note() -> None:
    code = "from pydantic import Field\n\n\nclass Candy(BaseModel):\n    count: int\n"
    declared = shape("class Candy(BaseModel):\n    tags: list[str] = Field(default_factory=list)\n")

    plan = plan_for(declared, code)

    assert plan.proposal.notes == ()
    assert "tags: list[str] = Field(default_factory=list)" in plan.patched_text


# Layout: what changes and what stays (11.2)


def test_the_decorators_body_and_docstring_of_a_function_do_not_change() -> None:
    code = (
        "from revenant.runtime import implements\n\n"
        '@implements("candy-ledger/REQ-1.1")\n'
        "def add(name: str) -> None:\n"
        '    """Add one candy:\n'
        '    keep it."""\n'
        "    return None\n"
    )

    plan = plan_for(shape("def add(name: str, count: int = 1) -> None: ..."), code)

    assert plan.patched_text == code.replace("def add(name: str) -> None:", "def add(name: str, count: int = 1) -> None:")


def test_a_method_is_patched_inside_its_class_and_its_siblings_stay() -> None:
    code = "class Ledger:\n    def add(self, name: str) -> None:\n        return None\n\n    def keep(self) -> None:\n        return None\n"

    plan = plan_for(shape("def add(self, name: str, count: int) -> None: ..."), code, qualified_name="Ledger.add")

    assert plan.patched_text == code.replace("def add(self, name: str) -> None:", "def add(self, name: str, count: int) -> None:")
    assert plan.proposal.notes == ()


def test_async_is_kept_when_the_declaration_is_not_async() -> None:
    plan = plan_for(shape("def fetch(limit: str) -> None: ..."), "async def fetch(limit: int) -> None:\n    return None\n")

    assert plan.patched_text == "async def fetch(limit: str) -> None:\n    return None\n"


def test_a_spec_tag_on_the_first_line_of_a_multi_line_signature_survives_the_fix() -> None:
    code = "def add(  # spec: candy-ledger/REQ-1.1\n    name: str,\n) -> None:\n    return None\n"

    plan = plan_for(shape("def add(name: str, count: int = 1) -> None: ..."), code)

    assert tag_references(code, "add") == [("candy-ledger", "REQ-1.1")]
    assert tag_references(plan.patched_text, "add") == [("candy-ledger", "REQ-1.1")]


def test_a_comment_on_a_changed_field_line_is_kept() -> None:
    code = "from pydantic import BaseModel\n\n\nclass Candy(BaseModel):\n    count: int = 2  # per shelf\n"

    plan = plan_for(shape("class Candy(BaseModel):\n    count: int = 1\n"), code)

    assert "    count: int = 1  # per shelf\n" in plan.patched_text


def test_missing_fields_go_after_the_docstring_when_the_class_has_no_fields() -> None:
    code = 'class Candy(BaseModel):\n    """Candy."""\n\n    def label(self) -> str:\n        return ""\n'

    plan = plan_for(shape("class Candy(BaseModel):\n    name: str\n"), code)

    assert plan.patched_text == 'class Candy(BaseModel):\n    """Candy."""\n    name: str\n\n    def label(self) -> str:\n        return ""\n'


def test_missing_fields_go_before_the_first_statement_when_there_is_no_docstring() -> None:
    code = 'class Candy(BaseModel):\n    def label(self) -> str:\n        return ""\n'

    plan = plan_for(shape("class Candy(BaseModel):\n    name: str\n"), code)

    assert plan.patched_text == 'class Candy(BaseModel):\n    name: str\n    def label(self) -> str:\n        return ""\n'


def test_a_class_whose_only_statement_is_an_extra_field_keeps_a_pass() -> None:
    plan = plan_for(shape("class Candy: ..."), "class Candy(BaseModel):\n    extra: int = 0\n")

    assert plan.patched_text == "class Candy(BaseModel):\n    pass\n"


def test_a_plain_class_that_should_be_a_model_is_unavailable() -> None:
    with pytest.raises(FixUnavailable, match="not a model"):
        plan_for(shape("class Candy(BaseModel):\n    name: str\n"), "class Candy:\n    pass\n")


def test_a_one_line_class_body_is_unavailable_when_its_fields_must_change() -> None:
    code = "from pydantic import BaseModel\n\n\nclass Candy(BaseModel): pass\n"

    with pytest.raises(FixUnavailable, match="shares a line"):
        plan_for(shape("class Candy(BaseModel):\n    name: str\n"), code)


def test_a_class_header_that_a_rename_cannot_rewrite_is_unavailable() -> None:
    code = "class \\\nLedger:\n    pass\n"

    with pytest.raises(FixUnavailable, match="rename can rewrite"):
        plan_for(shape("class Book: ..."), code)


# Plan fields and failures


def test_the_plan_records_the_finding_the_file_the_base_hash_and_the_diff() -> None:
    code = "def add(name: str) -> None:\n    return None\n"

    plan = plan_for(shape("def add(name: str, count: int = 1) -> None: ..."), code)

    assert plan.proposal.direction is Direction.CODE
    assert plan.proposal.finding_id == FINDING_ID
    assert plan.proposal.target_file == CODE_PATH
    assert plan.base_sha256 == content_sha256(code)
    assert plan.proposal.diff.startswith(f"--- a/{CODE_PATH}\n+++ b/{CODE_PATH}\n")


def test_a_byte_order_mark_stays_in_the_diff_so_that_the_first_line_matches_the_file() -> None:
    plan = plan_for(shape("def add(name: str, count: int = 1) -> None: ..."), "def add(name: str) -> None:\n    return None\n", has_bom=True)

    assert "-\ufeffdef add(name: str) -> None:\n" in plan.proposal.diff
    assert "+\ufeffdef add(name: str, count: int = 1) -> None:\n" in plan.proposal.diff


def test_a_forced_verification_failure_is_an_internal_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proposals, "compare_shapes", lambda spec_side, code_side: [Difference(kind=DifferenceKind.NAME, subject="add")])

    with pytest.raises(FixError, match="still differs"):
        plan_for(shape("def add(name: str) -> None: ..."), "def add(name: str) -> None:\n    return None\n")


def test_a_patch_that_extracts_a_different_definition_is_an_internal_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proposals, "extract_signature", lambda node: FunctionSignature(name="other"))

    with pytest.raises(FixError, match="still differs"):
        plan_for(shape("def add(name: str) -> None: ..."), "def add(name: str) -> None:\n    return None\n")


def test_a_patch_that_is_not_valid_python_is_an_internal_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(proposals, "replace_signature", lambda text, node, signature: "def (:\n")

    with pytest.raises(FixError, match="not valid Python"):
        plan_for(shape("def add(name: str) -> None: ..."), "def add(name: str) -> None:\n    return None\n")


def test_a_finding_that_is_not_haunted_is_refused() -> None:
    declared = shape("def add(name: str) -> None: ...")
    code_text = "def add(name: str) -> None:\n    return None\n"
    element = CodeElement(file=CODE_PATH, qualified_name="add", shape=shape(code_text), location=Location(file=CODE_PATH, line=1))
    declaration = InterfaceDeclaration(
        spec="candy-ledger",
        requirement_ids=("REQ-1.1",),
        qualified_name="add",
        shape=declared,
        location=Location(file=DESIGN_PATH, line=3),
        block_first_line=3,
        block_last_line=5,
    )
    finding = Finding(id=FINDING_ID, status=Status.ALIVE, severity=Severity.NONE, subject="add")

    with pytest.raises(ValueError, match="HAUNTED"):
        code_fix_plan(finding, Pairing(declaration=declaration, element=element), SourceFile(path=CODE_PATH, text=code_text))


# Property: applying the code plan makes the code equal the declaration (11.1, 11.5)

PARAMETER_NAMES = ["alpha", "beta", "count", "name", "amount", "items"]
PARAMETER_ANNOTATIONS = ["int", "str", "list[str]", "int | None", "dict[str, int]"]
PARAMETER_DEFAULTS = ["1", "'x'", "None", "[]", "2.5", "True"]
RETURN_ANNOTATIONS = [None, "None", "CandyItem", "int | None"]
FUNCTION_NAMES = ["add_candy", "list_candies", "eat", "stock"]
PARAMETER_SPECS = st.tuples(
    st.sampled_from(PARAMETER_NAMES),
    st.sampled_from(list(ParameterKind)),
    st.none() | st.sampled_from(PARAMETER_ANNOTATIONS),
    st.none() | st.sampled_from(PARAMETER_DEFAULTS),
)
SIGNATURE_SPECS = st.tuples(
    st.sampled_from(FUNCTION_NAMES),
    st.lists(PARAMETER_SPECS, max_size=5),
    st.sampled_from(RETURN_ANNOTATIONS),
    st.booleans(),
)
KINDS = list(ParameterKind)


def signature_from(name: str, specs: list, return_annotation: str | None, is_async: bool) -> FunctionSignature:
    """Return a valid signature built from random specs: unique names, one `*args` and one `**kwargs` at most, and no default before a required positional parameter."""
    order = {kind: index for index, kind in enumerate(KINDS)}
    chosen: list[tuple[int, str, ParameterKind, str | None, str | None]] = []
    names: set[str] = set()
    variadic: set[ParameterKind] = set()
    for spec_name, kind, annotation, default in specs:
        if spec_name in names:
            continue
        if kind in (ParameterKind.VAR_POSITIONAL, ParameterKind.VAR_KEYWORD):
            if kind in variadic:
                continue
            variadic.add(kind)
            default = None
        names.add(spec_name)
        chosen.append((order[kind], spec_name, kind, annotation, default))
    chosen.sort(key=lambda item: item[0])
    parameters: list[Parameter] = []
    seen_default = False
    for _, spec_name, kind, annotation, default in chosen:
        if kind in (ParameterKind.POSITIONAL_ONLY, ParameterKind.POSITIONAL_OR_KEYWORD):
            if default is not None:
                seen_default = True
            elif seen_default:
                default = "0"
        parameters.append(Parameter(name=spec_name, kind=kind, annotation=annotation, default=default))
    return FunctionSignature(name=name, parameters=tuple(parameters), return_annotation=return_annotation, is_async=is_async)


@settings(deadline=None)
@given(SIGNATURE_SPECS, SIGNATURE_SPECS)
def test_for_any_differing_function_the_code_plan_makes_the_code_equal_the_declaration(declared_spec: tuple, code_spec: tuple) -> None:  # type: ignore[type-arg]
    declared = signature_from(*declared_spec)
    code = signature_from(*code_spec)
    code_text = f"{render_signature(code)}\n    pass\n"

    plan = plan_for(declared, code_text)

    assert compare_shapes(declared, shape_of_node(element_node(plan.patched_text, None))) == []


FIELD_NAMES = ["name", "count", "amount", "items", "kind"]
FIELD_ANNOTATIONS = ["str", "int", "list[str]", "int | None"]
FIELD_DEFAULTS = ["1", "'x'", "None", "[]"]
FIELD_FACTORIES = ["list", "dict"]
CLASS_NAMES = ["CandyItem", "Ledger", "Box"]
FIELD_SPECS = st.tuples(
    st.sampled_from(FIELD_NAMES),
    st.sampled_from(FIELD_ANNOTATIONS),
    st.booleans(),
    st.sampled_from(FIELD_DEFAULTS),
    st.sampled_from(FIELD_FACTORIES),
    st.booleans(),
)


def class_from(name: str, kind: ModelKind | None, specs: list) -> ClassShape:
    names: set[str] = set()
    fields: list[ModelField] = []
    for field_name, annotation, optional, default, factory, use_factory in specs:
        if field_name in names:
            continue
        names.add(field_name)
        if not optional:
            fields.append(ModelField(name=field_name, annotation=annotation))
        elif use_factory:
            fields.append(ModelField(name=field_name, annotation=annotation, required=False, default_factory=factory))
        else:
            fields.append(ModelField(name=field_name, annotation=annotation, required=False, default=default))
    schema = None if kind is None else ModelSchema(kind=kind, fields=tuple(fields))
    return ClassShape(name=name, data_model=schema)


@settings(deadline=None)
@given(
    st.sampled_from(CLASS_NAMES),
    st.sampled_from([None, ModelKind.PYDANTIC, ModelKind.DATACLASS]),
    st.lists(FIELD_SPECS, max_size=4),
    st.sampled_from(CLASS_NAMES),
    st.sampled_from([None, ModelKind.PYDANTIC, ModelKind.DATACLASS]),
    st.lists(FIELD_SPECS, max_size=4),
)
def test_for_any_differing_class_the_code_plan_makes_the_code_equal_the_declaration(
    declared_name: str,
    declared_kind: ModelKind | None,
    declared_specs: list,
    code_name: str,
    code_kind: ModelKind | None,
    code_specs: list,
) -> None:
    declared = class_from(declared_name, declared_kind, declared_specs)
    code = class_from(code_name, code_kind, code_specs)
    code_text = f"{render_class(code)}\n"
    declared_has_fields = declared.data_model is not None and bool(declared.data_model.fields)
    if code.data_model is None and declared_has_fields:
        with pytest.raises(FixUnavailable):
            plan_for(declared, code_text)
        return

    plan = plan_for(declared, code_text)

    assert compare_shapes(declared, shape_of_node(element_node(plan.patched_text, None))) == []

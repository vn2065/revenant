import ast
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.declarations import extract_class, extract_signature
from revenant.code_scanner.rendering import render_class, render_signature
from revenant.models import ClassShape, FunctionSignature, ModelField, ModelKind, ModelSchema, Parameter, ParameterKind
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

RENDERING_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "code_scanner" / "rendering.py"
KIND = ParameterKind


def param(name: str, kind: ParameterKind = KIND.POSITIONAL_OR_KEYWORD, annotation: str | None = None, default: str | None = None) -> Parameter:
    return Parameter(name=name, kind=kind, annotation=annotation, default=default)


# Signatures: exact text (16.1)


def test_a_one_line_signature_shows_annotations_defaults_and_the_return_type() -> None:
    shape = FunctionSignature(
        name="add_candy",
        parameters=(param("name", annotation="str"), param("count", annotation="int", default="1")),
        return_annotation="None",
    )

    assert render_signature(shape) == "def add_candy(name: str, count: int = 1) -> None:"


def test_an_unannotated_default_has_no_spaces_around_the_equals_sign() -> None:
    assert render_signature(FunctionSignature(name="f", parameters=(param("count", default="1"),))) == "def f(count=1):"


def test_an_async_signature_starts_with_async_and_leaves_out_an_absent_return_type() -> None:
    shape = FunctionSignature(name="fetch", parameters=(param("limit", annotation="int"),), is_async=True)

    assert render_signature(shape) == "async def fetch(limit: int):"


def test_the_indent_is_written_before_the_first_line() -> None:
    assert render_signature(FunctionSignature(name="f"), indent="    ") == "    def f():"


def test_a_signature_of_exactly_88_characters_stays_on_one_line_and_89_wraps() -> None:
    fits = FunctionSignature(name="n" * 67, parameters=(param("a", annotation="int"),), return_annotation="None")
    too_long = FunctionSignature(name="n" * 68, parameters=(param("a", annotation="int"),), return_annotation="None")

    assert len(render_signature(fits)) == 88
    assert "\n" not in render_signature(fits)
    assert "\n" in render_signature(too_long)


def test_a_long_signature_puts_one_parameter_per_line_with_trailing_commas() -> None:
    parameters = tuple(param(f"parameter_{index}", annotation="int") for index in range(6))
    shape = FunctionSignature(name="a_long_function_name", parameters=parameters, return_annotation="dict[str, int]")

    lines = render_signature(shape, indent="    ").split("\n")

    assert lines[0] == "    def a_long_function_name("
    assert lines[1:-1] == [f"        parameter_{index}: int," for index in range(6)]
    assert lines[-1] == "    ) -> dict[str, int]:"


def test_the_marker_slash_follows_the_positional_only_parameters_and_the_bare_star_precedes_keyword_only_ones() -> None:
    shape = FunctionSignature(
        name="f",
        parameters=(
            param("a", KIND.POSITIONAL_ONLY),
            param("b", KIND.POSITIONAL_ONLY, default="1"),
            param("c"),
            param("d", KIND.KEYWORD_ONLY, default="2"),
        ),
    )

    assert render_signature(shape) == "def f(a, b=1, /, c, *, d=2):"


def test_var_positional_and_var_keyword_render_without_a_bare_star() -> None:
    shape = FunctionSignature(
        name="f",
        parameters=(param("args", KIND.VAR_POSITIONAL), param("d", KIND.KEYWORD_ONLY), param("kwargs", KIND.VAR_KEYWORD)),
    )

    assert render_signature(shape) == "def f(*args, d, **kwargs):"


# Classes: exact text (16.1)


def test_a_pydantic_model_renders_its_fields_with_defaults_and_factories() -> None:
    schema = ModelSchema(
        kind=ModelKind.PYDANTIC,
        fields=(
            ModelField(name="name", annotation="str"),
            ModelField(name="count", annotation="int", required=False, default="1"),
            ModelField(name="tags", annotation="list[str]", required=False, default_factory="list"),
        ),
    )

    assert render_class(ClassShape(name="CandyItem", data_model=schema)) == (
        "class CandyItem(BaseModel):\n    name: str\n    count: int = 1\n    tags: list[str] = Field(default_factory=list)"
    )


def test_a_dataclass_renders_its_decorator_and_its_factories_with_field() -> None:
    schema = ModelSchema(kind=ModelKind.DATACLASS, fields=(ModelField(name="items", annotation="list[int]", required=False, default_factory="list"),))

    assert render_class(ClassShape(name="Box", data_model=schema)) == "@dataclass\nclass Box:\n    items: list[int] = field(default_factory=list)"


def test_a_plain_class_renders_its_method_signatures_with_an_ellipsis_body() -> None:
    shape = ClassShape(name="Ledger", methods=(FunctionSignature(name="add", parameters=(param("self"),), return_annotation="None"),))

    assert render_class(shape) == "class Ledger:\n    def add(self) -> None:\n        ..."


def test_a_plain_class_without_members_gets_a_pass_body() -> None:
    assert render_class(ClassShape(name="Empty")) == "class Empty:\n    pass"


def test_an_optional_field_without_a_default_cannot_be_rendered() -> None:
    schema = ModelSchema(kind=ModelKind.PYDANTIC, fields=(ModelField(name="count", annotation="int", required=False),))

    with pytest.raises(ValueError, match="no default"):
        render_class(ClassShape(name="Broken", data_model=schema))


# Round trip (16.2): every generated shape extracts back equal from its rendered source.

NAMES = ["alpha", "beta", "count", "name", "amount", "items", "kind"]
FUNCTION_NAMES = ["add_candy", "list_candies", "eat", "stock"]
ANNOTATIONS = ["int", "str", "list[str]", "int | None", "dict[str, int]"]
DEFAULTS = ["1", "'x'", "None", "[]", "2.5", "True"]
RETURNS = [None, "None", "CandyItem", "int | None"]
KINDS = list(ParameterKind)
PARAMETER_SPECS = st.tuples(
    st.sampled_from(NAMES),
    st.sampled_from(KINDS),
    st.none() | st.sampled_from(ANNOTATIONS),
    st.none() | st.sampled_from(DEFAULTS),
)
SIGNATURE_SPECS = st.tuples(st.sampled_from(FUNCTION_NAMES), st.lists(PARAMETER_SPECS, max_size=6), st.sampled_from(RETURNS), st.booleans())


def signature_from(name: str, specs: list, return_annotation: str | None, is_async: bool) -> FunctionSignature:
    """Return a valid signature built from random specs: unique names, one `*args` and one `**kwargs` at most, defaults only at the end of the positional parameters."""
    order = {kind: index for index, kind in enumerate(KINDS)}
    chosen: list[tuple[int, str, ParameterKind, str | None, str | None]] = []
    names: set[str] = set()
    variadic: set[ParameterKind] = set()
    for spec_name, kind, annotation, default in specs:
        if spec_name in names:
            continue
        if kind in (KIND.VAR_POSITIONAL, KIND.VAR_KEYWORD):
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
        if kind in (KIND.POSITIONAL_ONLY, KIND.POSITIONAL_OR_KEYWORD):
            if default is not None:
                seen_default = True
            elif seen_default:
                default = "0"
        parameters.append(Parameter(name=spec_name, kind=kind, annotation=annotation, default=default))
    return FunctionSignature(name=name, parameters=tuple(parameters), return_annotation=return_annotation, is_async=is_async)


FIELD_SPECS = st.tuples(
    st.sampled_from(NAMES),
    st.sampled_from(ANNOTATIONS),
    st.booleans(),
    st.sampled_from(DEFAULTS),
    st.sampled_from(["list", "dict", "set"]),
    st.booleans(),
)


def class_from(name: str, kind: ModelKind | None, specs: list, methods: list[FunctionSignature]) -> ClassShape:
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
    return ClassShape(name=name, data_model=schema, methods=tuple(methods))


@settings(deadline=None)
@given(SIGNATURE_SPECS)
def test_every_generated_signature_extracts_back_equal_from_its_rendered_source(spec: tuple) -> None:  # type: ignore[type-arg]
    name, specs, return_annotation, is_async = spec
    shape = signature_from(name, specs, return_annotation, is_async)

    module = ast.parse(render_signature(shape) + "\n    ...\n")

    assert extract_signature(module.body[0]) == shape  # type: ignore[arg-type]


@settings(deadline=None)
@given(
    st.sampled_from(["CandyItem", "Ledger", "Box"]),
    st.sampled_from([None, ModelKind.PYDANTIC, ModelKind.DATACLASS]),
    st.lists(FIELD_SPECS, max_size=4),
    st.lists(SIGNATURE_SPECS, max_size=2),
)
def test_every_generated_class_extracts_back_equal_from_its_rendered_source(
    name: str,
    kind: ModelKind | None,
    field_specs: list,
    method_specs: list,
) -> None:
    methods = [signature_from(*spec) for spec in method_specs]
    shape = class_from(name, kind, field_specs, methods)

    module = ast.parse(render_class(shape) + "\n")

    assert extract_class(module.body[0]) == shape  # type: ignore[arg-type]


# Design conformance (16.1)


@pytest.mark.parametrize("name", ["render_signature", "render_class"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(RENDERING_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {"render_signature": render_signature, "render_class": render_class}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)

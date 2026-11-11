import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from revenant.drift.comparison import compare_models, compare_shapes, compare_signatures, describe_parameter
from revenant.models import ClassShape, Difference, DifferenceKind, FunctionSignature, ModelField, ModelKind, ModelSchema, Parameter, ParameterKind
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

COMPARISON_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "drift" / "comparison.py"
POSITIONAL = ParameterKind.POSITIONAL_OR_KEYWORD


def param(name: str, kind: ParameterKind = POSITIONAL, annotation: str | None = None, default: str | None = None) -> Parameter:
    return Parameter(name=name, kind=kind, annotation=annotation, default=default)


def signature(*parameters: Parameter, name: str = "add_candy", returns: str | None = None, is_async: bool = False) -> FunctionSignature:
    return FunctionSignature(name=name, parameters=tuple(parameters), return_annotation=returns, is_async=is_async)


def kinds(differences: list[Difference]) -> list[DifferenceKind]:
    return [difference.kind for difference in differences]


# Equal shapes (6.4)


def test_identical_signatures_have_no_differences() -> None:
    shape = signature(param("name", annotation="str"), param("count", annotation="int", default="1"), returns="int")

    assert compare_signatures(shape, shape) == []


def test_async_and_decorators_are_not_compared() -> None:
    assert compare_signatures(signature(is_async=True), signature(is_async=False)) == []


# Each difference kind (6.1)


@pytest.mark.parametrize(
    ("spec_side", "code_side", "expected"),
    [
        (signature(name="add_candy"), signature(name="add_candies"), DifferenceKind.NAME),
        (signature(param("name"), param("count")), signature(param("name")), DifferenceKind.PARAMETER_MISSING_IN_CODE),
        (signature(param("name")), signature(param("name"), param("count")), DifferenceKind.PARAMETER_EXTRA_IN_CODE),
        (signature(param("name")), signature(param("title")), DifferenceKind.PARAMETER_NAME),
        (
            signature(param("name", ParameterKind.POSITIONAL_ONLY)),
            signature(param("name", ParameterKind.POSITIONAL_OR_KEYWORD)),
            DifferenceKind.PARAMETER_KIND,
        ),
        (signature(param("name", annotation="str")), signature(param("name", annotation="int")), DifferenceKind.PARAMETER_ANNOTATION),
        (signature(param("name")), signature(param("name", annotation="str")), DifferenceKind.PARAMETER_ANNOTATION),
        (signature(param("count", default="1")), signature(param("count")), DifferenceKind.PARAMETER_OPTIONALITY),
        (signature(param("count")), signature(param("count", default="1")), DifferenceKind.PARAMETER_OPTIONALITY),
        (signature(param("count", default="1")), signature(param("count", default="10")), DifferenceKind.PARAMETER_DEFAULT),
        (signature(returns="int"), signature(returns="str"), DifferenceKind.RETURN_ANNOTATION),
        (signature(returns="int"), signature(), DifferenceKind.RETURN_ANNOTATION),
    ],
    ids=[
        "name",
        "missing-in-code",
        "extra-in-code",
        "parameter-name",
        "parameter-kind",
        "annotation-changed",
        "annotation-added",
        "default-removed",
        "default-added",
        "default-value",
        "return-annotation",
        "return-annotation-removed",
    ],
)
def test_each_difference_kind_is_reported_once(spec_side: FunctionSignature, code_side: FunctionSignature, expected: DifferenceKind) -> None:
    assert kinds(compare_signatures(spec_side, code_side)) == [expected]


def test_a_missing_parameter_names_its_declared_text_and_an_extra_one_its_code_text() -> None:
    missing = compare_signatures(signature(param("count", annotation="int", default="1")), signature())
    extra = compare_signatures(signature(), signature(param("count", annotation="int", default="1")))

    assert missing[0].subject == "count" and missing[0].spec_value == "count: int = 1" and missing[0].code_value is None
    assert extra[0].subject == "count" and extra[0].spec_value is None and extra[0].code_value == "count: int = 1"


def test_a_name_difference_shows_both_names_as_values() -> None:
    difference = compare_signatures(signature(name="add_candy"), signature(name="add_candies"))[0]

    assert (difference.spec_value, difference.code_value) == ("add_candy", "add_candies")


def test_anything_that_differs_at_one_position_is_reported_per_attribute() -> None:
    differences = compare_signatures(signature(param("count", annotation="int", default="1")), signature(param("total", annotation="str", default="2")))

    assert kinds(differences) == [DifferenceKind.PARAMETER_NAME, DifferenceKind.PARAMETER_ANNOTATION, DifferenceKind.PARAMETER_DEFAULT]


def test_a_reordered_parameter_list_gives_a_name_difference_at_each_changed_position() -> None:
    spec_side = signature(param("name"), param("count"))
    code_side = signature(param("count"), param("name"))

    assert kinds(compare_signatures(spec_side, code_side)) == [DifferenceKind.PARAMETER_NAME, DifferenceKind.PARAMETER_NAME]


def test_keyword_only_and_variadic_kinds_are_compared_as_kinds() -> None:
    spec_side = signature(param("items", ParameterKind.VAR_POSITIONAL))
    code_side = signature(param("items", ParameterKind.KEYWORD_ONLY))

    assert kinds(compare_signatures(spec_side, code_side)) == [DifferenceKind.PARAMETER_KIND]


def test_the_order_of_differences_is_fixed() -> None:
    differences = compare_signatures(
        signature(param("a", annotation="int"), param("b", default="1"), name="f", returns="int"),
        signature(param("x", annotation="str"), param("b"), name="g", returns="str"),
    )

    assert kinds(differences) == [
        DifferenceKind.NAME,
        DifferenceKind.PARAMETER_NAME,
        DifferenceKind.PARAMETER_ANNOTATION,
        DifferenceKind.PARAMETER_OPTIONALITY,
        DifferenceKind.RETURN_ANNOTATION,
    ]


# Describing parameters


@pytest.mark.parametrize(
    ("parameter", "text"),
    [
        (param("name"), "name"),
        (param("name", annotation="str"), "name: str"),
        (param("count", annotation="int", default="1"), "count: int = 1"),
        (param("tags", ParameterKind.VAR_POSITIONAL, annotation="str"), "*tags: str"),
        (param("extra", ParameterKind.VAR_KEYWORD), "**extra"),
    ],
)
def test_parameters_are_described_as_they_are_declared(parameter: Parameter, text: str) -> None:
    assert describe_parameter(parameter) == text


# Shapes of different kinds (6.4, 7.5)


def test_plain_classes_differ_only_by_name() -> None:
    assert compare_shapes(ClassShape(name="Ledger"), ClassShape(name="Ledger")) == []
    assert kinds(compare_shapes(ClassShape(name="Ledger"), ClassShape(name="Book"))) == [DifferenceKind.NAME]


def test_a_function_is_never_compared_with_a_class() -> None:
    with pytest.raises(TypeError):
        compare_shapes(signature(), ClassShape(name="Ledger"))


# Properties


parameter_names = st.sampled_from(["a", "b", "c"])
parameter_kinds = st.sampled_from([POSITIONAL, ParameterKind.KEYWORD_ONLY])
annotations = st.none() | st.sampled_from(["int", "str"])
defaults = st.none() | st.sampled_from(["1", "2"])
signatures = st.builds(
    lambda parameters, returns, is_async: FunctionSignature(
        name="f", parameters=tuple(parameters), return_annotation=returns, is_async=is_async
    ),
    st.lists(st.builds(Parameter, name=parameter_names, kind=parameter_kinds, annotation=annotations, default=defaults), max_size=3),
    annotations,
    st.booleans(),
)


@given(signatures, signatures)
def test_signatures_differ_exactly_when_their_declared_text_differs(first: FunctionSignature, second: FunctionSignature) -> None:
    same_text = (first.name, first.parameters, first.return_annotation) == (second.name, second.parameters, second.return_annotation)

    assert (compare_signatures(first, second) == []) is same_text


@given(signatures, signatures)
def test_the_comparison_is_symmetric_about_whether_anything_differs(first: FunctionSignature, second: FunctionSignature) -> None:
    assert (compare_signatures(first, second) == []) is (compare_signatures(second, first) == [])


@given(signatures)
def test_a_signature_never_differs_from_itself(shape: FunctionSignature) -> None:
    assert compare_signatures(shape, shape) == []


# Design conformance and tags


def field(name: str = "count", annotation: str | None = "int", required: bool = True, default: str | None = None, factory: str | None = None) -> ModelField:
    return ModelField(name=name, annotation=annotation, required=required, default=default, default_factory=factory)


def model(*fields: ModelField, name: str = "Candy") -> ClassShape:
    return ClassShape(name=name, data_model=ModelSchema(kind=ModelKind.PYDANTIC, fields=tuple(fields)))


# Models (7.3, 7.4, 7.5)


def test_identical_models_have_no_differences() -> None:
    shape = model(field("name", "str"), field("count", "int", required=False, default="1"))

    assert compare_models(shape, shape) == []


@pytest.mark.parametrize(
    ("spec_fields", "code_fields", "expected"),
    [
        ((field("name"), field("count")), (field("name"),), DifferenceKind.FIELD_MISSING_IN_CODE),
        ((field("name"),), (field("name"), field("count")), DifferenceKind.FIELD_EXTRA_IN_CODE),
        ((field("count", "int"),), (field("count", "str"),), DifferenceKind.FIELD_ANNOTATION),
        ((field("count", required=True),), (field("count", required=False, default="1"),), DifferenceKind.FIELD_OPTIONALITY),
        ((field("count", required=False, default="1"),), (field("count", required=True),), DifferenceKind.FIELD_OPTIONALITY),
        ((field("tags", required=False, factory="list"),), (field("tags", required=False, factory="dict"),), DifferenceKind.FIELD_DEFAULT_FACTORY),
        ((field("count", required=False, default="1"),), (field("count", required=False, factory="list"),), DifferenceKind.FIELD_DEFAULT_FACTORY),
        ((field("count", required=False, default="1"),), (field("count", required=False, default="2"),), DifferenceKind.FIELD_DEFAULT),
    ],
    ids=["missing", "extra", "annotation", "required-to-optional", "optional-to-required", "factory", "default-to-factory", "default-value"],
)
def test_each_field_difference_kind_is_reported_once(spec_fields: tuple[ModelField, ...], code_fields: tuple[ModelField, ...], expected: DifferenceKind) -> None:
    assert kinds(compare_models(model(*spec_fields), model(*code_fields))) == [expected]


def test_field_order_does_not_matter() -> None:
    assert compare_models(model(field("a"), field("b")), model(field("b"), field("a"))) == []


def test_a_required_status_change_does_not_also_report_the_default() -> None:
    differences = compare_models(model(field("count", required=True)), model(field("count", required=False, default="1")))

    assert kinds(differences) == [DifferenceKind.FIELD_OPTIONALITY]


def test_field_differences_name_the_field_and_show_both_sides() -> None:
    differences = compare_models(model(field("count", "int", required=False, default="1")), model(field("count", "int", required=False, default="10")))

    assert (differences[0].subject, differences[0].spec_value, differences[0].code_value) == ("count", "1", "10")


def test_missing_and_extra_fields_show_their_text() -> None:
    missing = compare_models(model(field("count", "int", required=False, default="1")), model())
    extra = compare_models(model(), model(field("tags", "list[str]", required=False, factory="list")))

    assert missing[0].spec_value == "count: int = 1" and missing[0].code_value is None
    assert extra[0].spec_value is None and extra[0].code_value == "tags: list[str] = default_factory(list)"


def test_a_class_without_model_data_has_no_fields_so_every_declared_field_is_missing() -> None:
    differences = compare_models(model(field("name"), field("count")), ClassShape(name="Candy"))

    assert kinds(differences) == [DifferenceKind.FIELD_MISSING_IN_CODE, DifferenceKind.FIELD_MISSING_IN_CODE]


def test_compare_shapes_reports_a_renamed_model_and_its_fields_together() -> None:
    differences = compare_shapes(model(field("count"), name="Candy"), model(field("count", "str"), name="Sweet"))

    assert kinds(differences) == [DifferenceKind.NAME, DifferenceKind.FIELD_ANNOTATION]


def test_compare_shapes_of_models_with_matching_fields_is_empty() -> None:
    assert compare_shapes(model(field("count")), model(field("count"))) == []


_FIELD_NAMES = ["a", "b", "c"]
_OPTIONAL = st.sampled_from([("1", None), ("2", None), (None, "list"), (None, "dict")])
_FIELD_DATA = st.tuples(st.sampled_from(["int", "str"]), st.booleans(), _OPTIONAL)
_MODEL_FIELDS = st.dictionaries(st.sampled_from(_FIELD_NAMES), _FIELD_DATA, max_size=3)


def _fields(data: dict[str, tuple[str, bool, tuple[str | None, str | None]]]) -> tuple[ModelField, ...]:
    built = []
    for name, (annotation, required, (default, factory)) in sorted(data.items()):
        if required:
            built.append(ModelField(name=name, annotation=annotation, required=True))
        else:
            built.append(ModelField(name=name, annotation=annotation, required=False, default=default, default_factory=factory))
    return tuple(built)


def _mapping(fields: tuple[ModelField, ...]) -> dict[str, tuple[object, ...]]:
    return {f.name: (f.annotation, f.required, f.default, f.default_factory) for f in fields}


@given(_MODEL_FIELDS, _MODEL_FIELDS)
def test_models_differ_exactly_when_their_fields_differ(first: dict, second: dict) -> None:  # type: ignore[type-arg]
    spec_side, code_side = model(*_fields(first)), model(*_fields(second))
    same = _mapping(_fields(first)) == _mapping(_fields(second))

    assert (compare_models(spec_side, code_side) == []) is same
    assert (compare_models(code_side, spec_side) == []) is same


@pytest.mark.parametrize("name", ["compare_signatures", "compare_shapes", "compare_models"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(COMPARISON_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {"compare_signatures": compare_signatures, "compare_shapes": compare_shapes, "compare_models": compare_models}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


def test_optional_and_union_spellings_of_a_field_compare_equal_through_extraction() -> None:
    from revenant.code_scanner.declarations import extract_class

    spec_side = extract_class(ast.parse("class Candy(BaseModel):\n    count: Optional[int] = None\n").body[0])  # type: ignore[arg-type]
    code_side = extract_class(ast.parse("class Candy(BaseModel):\n    count: int | None = None\n").body[0])  # type: ignore[arg-type]

    assert compare_models(spec_side, code_side) == []

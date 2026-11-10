import ast
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from revenant.drift.comparison import compare_shapes, compare_signatures, describe_parameter
from revenant.models import ClassShape, Difference, DifferenceKind, FunctionSignature, Parameter, ParameterKind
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


@pytest.mark.parametrize("name", ["compare_signatures", "compare_shapes"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(COMPARISON_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    function = {"compare_signatures": compare_signatures, "compare_shapes": compare_shapes}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)

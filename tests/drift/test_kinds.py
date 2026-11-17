import pytest

from revenant.drift.kinds import shape_kind
from revenant.models import ClassShape, FindingKind, FunctionSignature, ModelKind, ModelSchema


def function(name: str = "add") -> FunctionSignature:
    return FunctionSignature(name=name, parameters=(), return_annotation=None, is_async=False)


def model(name: str = "Candy") -> ClassShape:
    return ClassShape(name=name, data_model=ModelSchema(kind=ModelKind.PYDANTIC, fields=()))


@pytest.mark.parametrize(
    ("qualified_name", "shape", "kind"),
    [
        ("add_candy", function(), FindingKind.FUNCTION),
        ("Candy", function("Candy"), FindingKind.FUNCTION),
        ("Ledger.add", function(), FindingKind.METHOD),
        ("Ledger", ClassShape(name="Ledger"), FindingKind.CLASS),
        ("Candy", model(), FindingKind.MODEL),
        ("lowercase_model", model("lowercase_model"), FindingKind.MODEL),
    ],
)
def test_the_kind_comes_from_the_shape_and_the_name_never_from_its_case(qualified_name: str, shape: object, kind: FindingKind) -> None:
    assert shape_kind(qualified_name, shape) is kind  # type: ignore[arg-type]


def test_a_dotted_class_name_is_a_class_or_a_model_not_a_method() -> None:
    assert shape_kind("Ledger.Book", ClassShape(name="Book")) is FindingKind.CLASS
    assert shape_kind("Ledger.Book", model("Book")) is FindingKind.MODEL

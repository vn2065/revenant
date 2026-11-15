import ast
from pathlib import Path

import pytest

from revenant.models import Difference, DifferenceKind, ParameterKind
from revenant.report.wording import PARAMETER_KIND_WORDS, describe_difference
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

WORDING_FILE = Path(__file__).resolve().parents[2] / "src" / "revenant" / "report" / "wording.py"
SAMPLES = {
    DifferenceKind.NAME: Difference(kind=DifferenceKind.NAME, subject="add", spec_value="add", code_value="add_candy"),
    DifferenceKind.PARAMETER_MISSING_IN_CODE: Difference(kind=DifferenceKind.PARAMETER_MISSING_IN_CODE, subject="amount", spec_value="amount: int = 1"),
    DifferenceKind.PARAMETER_EXTRA_IN_CODE: Difference(kind=DifferenceKind.PARAMETER_EXTRA_IN_CODE, subject="amount", code_value="amount: int = 1"),
    DifferenceKind.PARAMETER_NAME: Difference(kind=DifferenceKind.PARAMETER_NAME, subject="name", spec_value="name", code_value="candy_name"),
    DifferenceKind.PARAMETER_KIND: Difference(kind=DifferenceKind.PARAMETER_KIND, subject="amount", spec_value="keyword_only", code_value="positional_or_keyword"),
    DifferenceKind.PARAMETER_OPTIONALITY: Difference(kind=DifferenceKind.PARAMETER_OPTIONALITY, subject="amount", code_value="5"),
    DifferenceKind.PARAMETER_ANNOTATION: Difference(kind=DifferenceKind.PARAMETER_ANNOTATION, subject="count", spec_value="int", code_value="str"),
    DifferenceKind.PARAMETER_DEFAULT: Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="amount", spec_value="1", code_value="5"),
    DifferenceKind.RETURN_ANNOTATION: Difference(kind=DifferenceKind.RETURN_ANNOTATION, subject="return", code_value="CandyItem"),
    DifferenceKind.FIELD_MISSING_IN_CODE: Difference(kind=DifferenceKind.FIELD_MISSING_IN_CODE, subject="flavor", spec_value="flavor: str"),
    DifferenceKind.FIELD_EXTRA_IN_CODE: Difference(kind=DifferenceKind.FIELD_EXTRA_IN_CODE, subject="flavor", code_value="flavor: str"),
    DifferenceKind.FIELD_OPTIONALITY: Difference(kind=DifferenceKind.FIELD_OPTIONALITY, subject="flavor", spec_value="required", code_value="optional"),
    DifferenceKind.FIELD_ANNOTATION: Difference(kind=DifferenceKind.FIELD_ANNOTATION, subject="count", spec_value="int", code_value="str"),
    DifferenceKind.FIELD_DEFAULT: Difference(kind=DifferenceKind.FIELD_DEFAULT, subject="count", spec_value="1", code_value="5"),
    DifferenceKind.FIELD_DEFAULT_FACTORY: Difference(kind=DifferenceKind.FIELD_DEFAULT_FACTORY, subject="tags", spec_value="list", code_value="dict"),
}

# The four examples of Requirement 18, then one sentence for every other row of the design table.
REQUIREMENT_EXAMPLES = [
    (Difference(kind=DifferenceKind.PARAMETER_NAME, subject="name", spec_value="name", code_value="candy_name"), "Parameter renamed: `name` → `candy_name`"),
    (Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject="amount", spec_value="1", code_value="5"), "Default changed: `amount` 1 → 5"),
    (Difference(kind=DifferenceKind.FIELD_ANNOTATION, subject="count", spec_value="int", code_value="str"), "Field type changed: `count` int → str"),
    (Difference(kind=DifferenceKind.FIELD_MISSING_IN_CODE, subject="flavor", spec_value="flavor: str"), "Field missing in code: `flavor`"),
]
TABLE_SENTENCES = [
    (SAMPLES[DifferenceKind.NAME], "Name changed: `add` → `add_candy`"),
    (SAMPLES[DifferenceKind.PARAMETER_MISSING_IN_CODE], "Parameter missing in code: `amount`"),
    (SAMPLES[DifferenceKind.PARAMETER_EXTRA_IN_CODE], "Parameter added in code: `amount`"),
    (SAMPLES[DifferenceKind.PARAMETER_KIND], "Parameter kind changed: `amount` keyword-only → positional or keyword"),
    (SAMPLES[DifferenceKind.PARAMETER_OPTIONALITY], "Default changed: `amount` none → 5"),
    (SAMPLES[DifferenceKind.PARAMETER_ANNOTATION], "Parameter type changed: `count` int → str"),
    (SAMPLES[DifferenceKind.RETURN_ANNOTATION], "Return type changed: none → CandyItem"),
    (SAMPLES[DifferenceKind.FIELD_EXTRA_IN_CODE], "Field added in code: `flavor`"),
    (SAMPLES[DifferenceKind.FIELD_OPTIONALITY], "Became optional: `flavor`"),
    (SAMPLES[DifferenceKind.FIELD_DEFAULT], "Default changed: `count` 1 → 5"),
    (SAMPLES[DifferenceKind.FIELD_DEFAULT_FACTORY], "Default factory changed: `tags` list → dict"),
]


# Every kind (18.1)


def test_the_samples_cover_every_difference_kind_exactly_once() -> None:
    assert set(SAMPLES) == set(DifferenceKind)


@pytest.mark.parametrize("kind", list(DifferenceKind))
def test_every_kind_gives_one_non_empty_line(kind: DifferenceKind) -> None:
    sentence = describe_difference(SAMPLES[kind])

    assert sentence
    assert "\n" not in sentence


# The sentences of Requirement 18 and the design table (18.2)


@pytest.mark.parametrize(("difference", "expected"), REQUIREMENT_EXAMPLES)
def test_the_requirement_examples_come_out_exactly_as_written(difference: Difference, expected: str) -> None:
    assert describe_difference(difference) == expected


@pytest.mark.parametrize(("difference", "expected"), TABLE_SENTENCES)
def test_each_table_row_gives_its_sentence(difference: Difference, expected: str) -> None:
    assert describe_difference(difference) == expected


def test_a_field_status_reads_became_required_when_the_code_side_is_required() -> None:
    difference = Difference(kind=DifferenceKind.FIELD_OPTIONALITY, subject="flavor", spec_value="optional", code_value="required")

    assert describe_difference(difference) == "Became required: `flavor`"


@pytest.mark.parametrize(
    ("difference", "expected"),
    [
        (Difference(kind=DifferenceKind.PARAMETER_OPTIONALITY, subject="amount", spec_value="5"), "Default changed: `amount` 5 → none"),
        (Difference(kind=DifferenceKind.RETURN_ANNOTATION, subject="return", spec_value="int"), "Return type changed: int → none"),
        (Difference(kind=DifferenceKind.FIELD_DEFAULT, subject="count", spec_value="1"), "Default changed: `count` 1 → none"),
        (Difference(kind=DifferenceKind.FIELD_DEFAULT_FACTORY, subject="tags", code_value="dict"), "Default factory changed: `tags` none → dict"),
    ],
)
def test_a_missing_value_is_shown_as_none(difference: Difference, expected: str) -> None:
    assert describe_difference(difference) == expected


@pytest.mark.parametrize("kind_value", [kind.value for kind in ParameterKind])
def test_every_parameter_kind_is_written_in_plain_words(kind_value: str) -> None:
    difference = Difference(kind=DifferenceKind.PARAMETER_KIND, subject="amount", spec_value=kind_value, code_value="keyword_only")

    sentence = describe_difference(difference)

    assert f"`amount` {PARAMETER_KIND_WORDS[kind_value]} → " in sentence


def test_a_return_annotation_names_no_function() -> None:
    assert describe_difference(SAMPLES[DifferenceKind.RETURN_ANNOTATION]) == "Return type changed: none → CandyItem"


# Pure function (18.5)


def test_the_same_difference_always_gives_the_same_sentence() -> None:
    copy = Difference(kind=DifferenceKind.FIELD_ANNOTATION, subject="count", spec_value="int", code_value="str")

    assert describe_difference(copy) == describe_difference(copy) == describe_difference(SAMPLES[DifferenceKind.FIELD_ANNOTATION])


# Design conformance and tags


def test_describe_difference_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["describe_difference"]
    implemented = next(node for node in ast.parse(WORDING_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "describe_difference")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(describe_difference)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)

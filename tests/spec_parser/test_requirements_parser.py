import ast
import re
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.models import Criterion, ErrorKind, Location, Requirement, ScanError
from revenant.project import read_spec_file
from revenant.runtime import REQUIREMENTS_ATTRIBUTE
from revenant.spec_parser import requirements_parser
from revenant.spec_parser.requirements_parser import parse_requirements, requirement_ids

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PARSER_FILE = REPOSITORY_ROOT / "src" / "revenant" / "spec_parser" / "requirements_parser.py"
FILE = ".kiro/specs/candy-ledger/requirements.md"


def document(*lines: str) -> str:
    return "\n".join(lines) + "\n"


def parse(text: str) -> tuple[list[Requirement], list[ScanError]]:
    return parse_requirements(text, FILE)


def location(line: int) -> Location:
    return Location(file=FILE, line=line)


def error_lines(errors: list[ScanError]) -> list[int]:
    assert all(error.kind is ErrorKind.SPEC_SYNTAX for error in errors)
    return [error.location.line for error in errors]  # type: ignore[union-attr]


KIRO_DEFAULT = document(
    "# Requirements Document",  # 1
    "",
    "## Introduction",
    "",
    "Candy Ledger tracks trick-or-treat candy.",  # 5
    "",
    "## Requirements",
    "",
    "### Requirement 1",
    "",  # 10
    "**User Story:** As a parent, I want to record candy, so that nothing goes missing.",
    "",
    "#### Acceptance Criteria",
    "",
    "1. WHEN a candy is added THEN the system SHALL store it",  # 15
    "2. IF the count is negative THEN the system SHALL reject it",
    "",
    "### Requirement 2",
    "",
    "**User Story:** As a child, I want to see my candy, so that I can plan.",  # 20
    "",
    "#### Acceptance Criteria",
    "",
    "1. WHEN the list is requested THEN the system SHALL return every candy",
)


# The Kiro format (1.2, 1.4)


def test_kiro_default_format_without_titles() -> None:
    requirements, errors = parse(KIRO_DEFAULT)

    assert errors == []
    assert requirements == [
        Requirement(
            number=1,
            title=None,
            user_story="As a parent, I want to record candy, so that nothing goes missing.",
            criteria=(
                Criterion(number=1, text="WHEN a candy is added THEN the system SHALL store it", location=location(15)),
                Criterion(number=2, text="IF the count is negative THEN the system SHALL reject it", location=location(16)),
            ),
            location=location(9),
        ),
        Requirement(
            number=2,
            title=None,
            user_story="As a child, I want to see my candy, so that I can plan.",
            criteria=(Criterion(number=1, text="WHEN the list is requested THEN the system SHALL return every candy", location=location(24)),),
            location=location(18),
        ),
    ]


@pytest.mark.parametrize(
    "heading, title",
    [
        ("### Requirement 3: Add candy", "Add candy"),
        ("### Requirement 3:Add candy", "Add candy"),
        ("### Requirement 3:   Add candy   ", "Add candy"),
        ("### Requirement 3: Ratio: 2:1 candy", "Ratio: 2:1 candy"),
        ("### Requirement 3", None),
        ("### Requirement 3   ", None),
        ("### Requirement 3:", None),
        ("### Requirement 3:   ", None),
    ],
)
def test_requirement_headings_with_and_without_titles(heading: str, title: str | None) -> None:
    requirements, errors = parse(document(heading))

    assert errors == []
    assert [(requirement.number, requirement.title) for requirement in requirements] == [(3, title)]


def test_numbers_are_read_as_written_with_gaps_and_leading_zeros_kept() -> None:
    requirements, errors = parse(
        document(
            "### Requirement 1",
            "#### Acceptance Criteria",
            "1. a",
            "3. c",
            "4. d",
            "### Requirement 2",
            "### Requirement 007",
            "#### Acceptance Criteria",
            "010. j",
            "### Requirement 5",
        )
    )

    assert errors == []
    assert [requirement.number for requirement in requirements] == [1, 2, 7, 5]
    assert [criterion.number for criterion in requirements[0].criteria] == [1, 3, 4]
    assert [criterion.number for criterion in requirements[2].criteria] == [10]


def test_requirements_and_criteria_are_returned_in_file_order() -> None:
    requirements, _ = parse(document("### Requirement 9", "#### Acceptance Criteria", "2. b", "1. a", "### Requirement 4"))

    assert [requirement.number for requirement in requirements] == [9, 4]
    assert [criterion.number for criterion in requirements[0].criteria] == [2, 1]


def test_the_file_argument_is_used_in_every_location() -> None:
    requirements, errors = parse_requirements(document("### Requirement 1", "#### Acceptance Criteria", "1. a", "1. again"), "x/r.md")

    assert requirements[0].location.file == "x/r.md"
    assert requirements[0].criteria[0].location.file == "x/r.md"
    assert errors[0].location is not None and errors[0].location.file == "x/r.md"


def test_an_empty_document_has_no_requirements_and_no_errors() -> None:
    assert parse("") == ([], [])


def test_text_outside_requirements_is_ignored() -> None:
    requirements, errors = parse(
        document(
            "# Requirements Document",
            "## Introduction",
            "1. A numbered list in the introduction",
            "- a bullet",
            "**User Story:** not inside a requirement",
            "## Glossary",
            "- **Spec**: a folder",
            "## Acceptance Criteria",
            "1. not a criterion",
            "## Requirements",
            "### Requirement 1",
        )
    )

    assert errors == []
    assert requirements == [Requirement(number=1, location=location(11))]


# User stories


def test_a_user_story_continues_until_a_blank_line() -> None:
    requirements, errors = parse(
        document(
            "### Requirement 1",
            "**User Story:** As a parent,",
            "  I want to record candy,",
            "so that nothing goes missing.",
            "",
            "This paragraph is not part of the story.",
        )
    )

    assert errors == []
    assert requirements[0].user_story == "As a parent, I want to record candy, so that nothing goes missing."


@pytest.mark.parametrize(
    "line, story",
    [
        ("**User Story:** As a parent", "As a parent"),
        ("**User Story**: As a parent", "As a parent"),
        ("  **User Story:**   As a parent   ", "As a parent"),
        ("**User Story:**", None),
        ("User Story: not bold", None),
    ],
)
def test_user_story_markers(line: str, story: str | None) -> None:
    requirements, errors = parse(document("### Requirement 1", line))

    assert errors == []
    assert requirements[0].user_story == story


def test_a_heading_ends_the_user_story() -> None:
    requirements, _ = parse(document("### Requirement 1", "**User Story:** As a parent", "#### Acceptance Criteria", "1. a"))

    assert requirements[0].user_story == "As a parent"
    assert requirements[0].criteria[0].text == "a"


# Acceptance criteria text


def test_criteria_continue_on_lazy_and_indented_lines() -> None:
    requirements, errors = parse(
        document(
            "### Requirement 1",
            "#### Acceptance Criteria",
            "1. WHEN a candy is added,",
            "THE system SHALL store it",
            "   and log it.",
            "",
            "   An indented paragraph after a blank line still belongs to criterion 1.",
            "   - an indented sub-bullet belongs to it too",
            "",
            "A paragraph that is not indented belongs to no criterion.",
            "Nor does this lazy line after it.",
            "2. The second criterion.",
        )
    )

    assert errors == []
    assert [criterion.text for criterion in requirements[0].criteria] == [
        "WHEN a candy is added, THE system SHALL store it and log it. "
        "An indented paragraph after a blank line still belongs to criterion 1. "
        "- an indented sub-bullet belongs to it too",
        "The second criterion.",
    ]


@pytest.mark.parametrize("line", ["1.", "1.   ", "1.\t"])
def test_a_criterion_may_have_no_text(line: str) -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", line))

    assert errors == []
    assert requirements[0].criteria == (Criterion(number=1, text="", location=location(3)),)


def test_an_indented_numbered_line_continues_the_criterion() -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. Steps:", "   1. first step"))

    assert errors == []
    assert [criterion.text for criterion in requirements[0].criteria] == ["Steps: 1. first step"]


# Headings end the criteria list or the requirement


def test_a_level_four_heading_ends_the_criteria_list_and_a_second_list_continues_the_numbering() -> None:
    requirements, errors = parse(
        document(
            "### Requirement 1",
            "#### Acceptance Criteria",
            "1. a",
            "#### Notes",
            "1. not a criterion",
            "#### Acceptance Criteria",
            "2. b",
            "1. duplicate of a",  # 8
        )
    )

    assert [criterion.number for criterion in requirements[0].criteria] == [1, 2]
    assert error_lines(errors) == [8]
    assert "lines 3 and 8" in errors[0].message


@pytest.mark.parametrize("heading", ["# Appendix", "## Appendix", "### Appendix"])
def test_a_level_one_to_three_heading_ends_the_requirement(heading: str) -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", heading, "2. not a criterion", "- a bullet"))

    assert errors == []
    assert [criterion.number for criterion in requirements[0].criteria] == [1]


@pytest.mark.parametrize("indent", ["", " ", "  ", "   "])
def test_headings_may_be_indented_by_up_to_three_spaces(indent: str) -> None:
    requirements, errors = parse(document(f"{indent}### Requirement 1", f"{indent}#### Acceptance Criteria", "1. a"))

    assert errors == []
    assert [(requirement.number, len(requirement.criteria)) for requirement in requirements] == [(1, 1)]


def test_a_line_indented_by_four_spaces_is_not_a_heading() -> None:
    requirements, errors = parse(document("### Requirement 1", "    ### Requirement 2"))

    assert errors == []
    assert [requirement.number for requirement in requirements] == [1]


@pytest.mark.parametrize("line", ["#hashtag continues the criterion", "#requirements are a hashtag here", "####continued"])
def test_a_hash_without_a_space_is_not_a_heading(line: str) -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", line))

    assert errors == []
    assert requirements[0].criteria[0].text == f"a {line}"


# Duplicates (1.5)


def test_a_duplicate_requirement_is_an_error_naming_both_lines_and_the_first_is_kept() -> None:
    requirements, errors = parse(
        document(
            "### Requirement 1: First",
            "#### Acceptance Criteria",
            "1. kept",
            "### Requirement 1: Second",  # 4
            "#### Acceptance Criteria",
            "1. dropped",
        )
    )

    assert [(requirement.title, [criterion.text for criterion in requirement.criteria]) for requirement in requirements] == [("First", ["kept"])]
    assert error_lines(errors) == [4]
    assert errors[0].message == "Requirement 1 is defined twice, on lines 1 and 4."


def test_a_duplicate_criterion_is_an_error_naming_both_lines_and_its_text_is_not_absorbed() -> None:
    requirements, errors = parse(
        document(
            "### Requirement 2",
            "#### Acceptance Criteria",
            "1. kept",
            "1. dropped",  # 4
            "dropped continuation",
            "2. next",
        )
    )

    assert [(criterion.number, criterion.text) for criterion in requirements[0].criteria] == [(1, "kept"), (2, "next")]
    assert error_lines(errors) == [4]
    assert errors[0].message == "Requirement 2 has two acceptance criteria numbered 1, on lines 3 and 4."


def test_the_same_criterion_number_in_different_requirements_is_fine() -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", "### Requirement 2", "#### Acceptance Criteria", "1. b"))

    assert errors == []
    assert [requirement.criteria[0].text for requirement in requirements] == ["a", "b"]


# Near misses are errors, not silently ignored


@pytest.mark.parametrize(
    "heading",
    [
        "### Requirement One",
        "### Requirement 1 - Title",
        "### Requirement 1. Title",
        "### Requirement 1 ###",
        "###Requirement 1",
        "###requirement: Title",
        "  ###Requirement 1",
        "###  Requirement 1",
        "### requirement 1",
        "### REQUIREMENT 1",
        "### Requirement",
        "### Requirement:",
        "### Requirement traceability",
        "### Requirement \u0663",
        "### Requirement \uff11",
        "# Requirement 1",
        "## Requirement 1",
        "#### Requirement 1",
        "###### requirement 12: Title",
    ],
)
def test_malformed_requirement_headings_are_errors(heading: str) -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", heading, "#### Acceptance Criteria", "2. b"))

    assert [requirement.number for requirement in requirements] == [1]
    assert [criterion.number for criterion in requirements[0].criteria] == [1]
    assert error_lines(errors) == [4]
    assert "### Requirement N" in errors[0].message


@pytest.mark.parametrize(
    "heading",
    ["## Requirements", "# Requirements Document", "## Requirement traceability", "### Requirements overview", "### Requirementless", "#### Requirements"],
)
def test_ordinary_headings_that_mention_requirements_are_not_errors(heading: str) -> None:
    _, errors = parse(document(heading, "### Requirement 1"))

    assert errors == []


@pytest.mark.parametrize(
    "line",
    [
        "### Acceptance Criteria",
        "#### acceptance criteria",
        "#### Acceptance Criteria:",
        "#### Acceptance  Criteria",
        "##### Acceptance Criteria",
        "**Acceptance Criteria**",
        "**Acceptance Criteria:**",
        "Acceptance Criteria:",
        "_Acceptance criteria_",
    ],
)
def test_malformed_acceptance_criteria_headings_inside_a_requirement_are_errors(line: str) -> None:
    requirements, errors = parse(document("### Requirement 1", line, "1. a"))

    assert requirements[0].criteria == ()
    assert error_lines(errors) == [2]


def test_a_sentence_about_acceptance_criteria_is_not_an_error() -> None:
    _, errors = parse(document("### Requirement 1", "Acceptance criteria are listed below.", "#### Acceptance Criteria", "1. a"))

    assert errors == []


@pytest.mark.parametrize(
    "line",
    ["- WHEN x", "* WHEN x", "+ WHEN x", "-", "1) WHEN x", "2.5 WHEN x", "1.WHEN x", "\u0663. WHEN x", "\uff11. WHEN x"],
)
def test_criteria_that_are_not_numbered_items_are_errors(line: str) -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", line, "continuation?"))

    assert [(criterion.number, criterion.text) for criterion in requirements[0].criteria] == [(1, "a")]
    assert error_lines(errors) == [4]
    assert "`N. text`" in errors[0].message


# Code blocks and comments are skipped


@pytest.mark.parametrize(
    "block",
    [
        ["```", "### Requirement 9", "1. fake", "```"],
        ["```python", "### Requirement 9", "```"],
        ["~~~", "### Requirement 9", "~~~"],
        ["````", "```", "### Requirement 9", "```", "````"],
        ["~~~~", "```", "### Requirement 9", "~~~~"],
        ["   ```", "### Requirement 9", "   ```"],
        ["```", "### Requirement 9", "````   "],
        ["<!--", "### Requirement 9", "1. hidden", "-->"],
        ["<!-- ### Requirement 9 -->"],
        ["  <!-- start", "### Requirement 9", "end -->"],
    ],
    ids=["backticks", "info-string", "tildes", "long-fence", "mixed-fence", "indented-fence", "longer-closer", "comment", "one-line-comment", "indented-comment"],
)
def test_requirements_inside_code_blocks_and_comments_are_ignored(block: list[str]) -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", *block, "2. b"))

    assert errors == []
    assert [requirement.number for requirement in requirements] == [1]
    assert [(criterion.number, criterion.text) for criterion in requirements[0].criteria] == [(1, "a"), (2, "b")]


def test_a_code_block_ends_the_criterion_before_it() -> None:
    requirements, _ = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", "```", "code", "```", "not a continuation"))

    assert requirements[0].criteria[0].text == "a"


def test_a_line_indented_by_four_spaces_does_not_open_a_fence() -> None:
    requirements, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", "    ```", "### Requirement 2"))

    assert errors == []
    assert [requirement.number for requirement in requirements] == [1, 2]


@pytest.mark.parametrize("opening, line", [("```", 2), ("~~~", 2), ("<!--", 2)])
def test_an_unclosed_code_block_or_comment_is_an_error_at_its_opening_line(opening: str, line: int) -> None:
    requirements, errors = parse(document("### Requirement 1", opening, "### Requirement 2"))

    assert [requirement.number for requirement in requirements] == [1]
    assert error_lines(errors) == [line]
    assert "never closed" in errors[0].message


def test_a_fence_is_only_closed_by_the_same_character() -> None:
    _, errors = parse(document("```", "~~~", "### Requirement 9"))

    assert error_lines(errors) == [1]


# Line endings and error order


def test_stray_carriage_returns_are_ignored() -> None:
    assert parse(KIRO_DEFAULT.replace("\n", "\r\n")) == parse(KIRO_DEFAULT)


def test_errors_are_sorted_by_line() -> None:
    _, errors = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", "1. b", "- c", "```"))

    assert error_lines(errors) == [4, 5, 6]


# This repository's own specs


@pytest.mark.parametrize(
    "spec, requirement_count, criterion_count, last_title",
    [
        ("drift-detector-core", 22, 132, "Contracts in the report"),
        ("drift-detector-hardening", 4, 10, "Identical output across operating systems"),
    ],
)
def test_this_repositorys_specs_parse_without_errors(spec: str, requirement_count: int, criterion_count: int, last_title: str) -> None:
    source = read_spec_file(REPOSITORY_ROOT, f".kiro/specs/{spec}/requirements.md")
    assert not isinstance(source, ScanError)

    requirements, errors = parse_requirements(source.text, source.path)

    assert errors == []
    assert [requirement.number for requirement in requirements] == list(range(1, requirement_count + 1))
    assert sum(len(requirement.criteria) for requirement in requirements) == criterion_count
    assert requirements[-1].title == last_title
    assert all(requirement.user_story and requirement.user_story.startswith("As ") for requirement in requirements)


def test_core_requirement_5_criterion_6_is_read_in_full() -> None:
    source = read_spec_file(REPOSITORY_ROOT, ".kiro/specs/drift-detector-core/requirements.md")
    assert not isinstance(source, ScanError)

    requirement = parse_requirements(source.text, source.path)[0][4]

    assert requirement.number == 5
    assert [criterion.number for criterion in requirement.criteria] == [1, 2, 3, 4, 5, 6, 7]
    assert requirement.criteria[5].text.startswith("THE Drift Detector SHALL treat a tag naming `REQ-N` as covering `REQ-N`")
    assert source.text.split("\n")[requirement.criteria[5].location.line - 1].startswith("6. THE Drift Detector")


# requirement_ids


def test_requirement_ids_lists_every_requirement_and_criterion_id() -> None:
    requirements, _ = parse(document("### Requirement 1", "#### Acceptance Criteria", "1. a", "3. c", "### Requirement 12", "### Requirement 2", "#### Acceptance Criteria", "10. j"))

    assert requirement_ids(requirements) == frozenset({"REQ-1", "REQ-1.1", "REQ-1.3", "REQ-12", "REQ-2", "REQ-2.10"})


def test_requirement_ids_of_nothing_is_empty() -> None:
    assert requirement_ids([]) == frozenset()


def test_requirement_ids_of_this_repositorys_core_spec() -> None:
    source = read_spec_file(REPOSITORY_ROOT, ".kiro/specs/drift-detector-core/requirements.md")
    assert not isinstance(source, ScanError)

    ids = requirement_ids(parse_requirements(source.text, source.path)[0])

    assert len(ids) == 22 + 132
    assert {"REQ-1", "REQ-3.14", "REQ-5.7", "REQ-18.5", "REQ-19.5", "REQ-19.6", "REQ-20.4", "REQ-21.4", "REQ-22.4"} <= ids


# Design conformance and tags


@pytest.mark.parametrize("name", ["parse_requirements", "requirement_ids"])
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(PARSER_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    expected_tag = tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)
    function = {"parse_requirements": parse_requirements, "requirement_ids": requirement_ids}[name]

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(function)[REQUIREMENTS_ATTRIBUTE] == expected_tag
    assert all(isinstance(argument, ast.Constant) for decorator in implemented.decorator_list for argument in decorator.args)  # type: ignore[attr-defined]


# Property tests

plain_text = st.from_regex(r"[A-Za-z][A-Za-z0-9 ,;'()]{0,24}", fullmatch=True).filter(
    lambda text: not re.fullmatch(r"[*_ \t]*acceptance[ \t]+criteria[*_: \t]*", text, re.IGNORECASE)
)
NOISE_BLOCKS = [
    ["```text", "### Requirement 999", "1. fake criterion", "```"],
    ["~~~~", "```", "### Requirement 998", "~~~~"],
    ["<!--", "### Requirement 997", "1. hidden", "-->"],
    ["<!-- a one-line comment -->"],
    ["A paragraph that belongs to nothing."],
    ["#### Notes", "", "1. not a criterion"],
]


@st.composite
def requirement_documents(draw: st.DrawFn) -> tuple[str, list[Requirement]]:
    """A requirements.md in Kiro's format with noise, and the requirements it must parse to."""
    lines = ["# Requirements Document", "", "## Introduction", "", draw(plain_text), "", "## Requirements", ""]
    expected: list[Requirement] = []

    def noise() -> None:
        if draw(st.booleans()):
            lines.extend(["", *draw(st.sampled_from(NOISE_BLOCKS)), ""])

    for number in draw(st.lists(st.integers(min_value=1, max_value=200), max_size=5, unique=True)):
        title = draw(st.none() | plain_text)
        heading_line = len(lines) + 1
        lines.extend([f"### Requirement {number}" + ("" if title is None else f": {title}"), ""])
        story = draw(st.none() | st.lists(plain_text, min_size=1, max_size=3))
        if story is not None:
            lines.extend([f"**User Story:** {story[0]}", *story[1:], ""])
        noise()
        criteria: list[Criterion] = []
        if draw(st.booleans()):
            lines.extend(["#### Acceptance Criteria", ""])
            for criterion_number in draw(st.lists(st.integers(min_value=1, max_value=50), max_size=4, unique=True)):
                first = draw(plain_text)
                criterion_line = len(lines) + 1
                lines.append(f"{criterion_number}. {first}")
                parts = [first]
                for indented, continuation in draw(st.lists(st.tuples(st.booleans(), plain_text), max_size=2)):
                    lines.extend(["", f"   {continuation}"] if indented else [continuation])
                    parts.append(continuation)
                criteria.append(Criterion(number=criterion_number, text=" ".join(part.strip() for part in parts), location=location(criterion_line)))
            noise()
        lines.append("")
        expected.append(
            Requirement(
                number=number,
                title=None if title is None else title.strip(),
                user_story=None if story is None else " ".join(part.strip() for part in story),
                criteria=tuple(criteria),
                location=location(heading_line),
            )
        )
    return "\n".join(lines) + "\n", expected


@settings(deadline=None)
@given(requirement_documents())
def test_generated_documents_parse_to_exactly_their_requirements(generated: tuple[str, list[Requirement]]) -> None:
    text, expected = generated

    assert parse(text) == (expected, [])
    assert parse(text.replace("\n", "\r\n")) == (expected, [])


LINE_PIECES = [
    "### Requirement 1",
    "### Requirement 2: Title",
    "### Requirement 2",
    "### Requirement x",
    "## Requirements",
    "## Section",
    "#### Acceptance Criteria",
    "#### Notes",
    "**Acceptance Criteria**",
    "**User Story:** story",
    "1. one",
    "2. two",
    "1.5 weird",
    "- bullet",
    "   indented",
    "text",
    "",
    "```",
    "~~~",
    "<!--",
    "-->",
    "<!-- x -->",
]


@settings(deadline=None)
@given(st.lists(st.sampled_from(LINE_PIECES), max_size=25))
def test_any_line_soup_parses_without_crashing_and_keeps_its_invariants(lines: list[str]) -> None:
    text = "\n".join(lines)
    line_count = len(text.split("\n"))

    requirements, errors = parse(text)

    assert parse(text) == (requirements, errors)
    assert len({requirement.number for requirement in requirements}) == len(requirements)
    for requirement in requirements:
        assert requirements_parser._REQUIREMENT_HEADING.fullmatch(lines[requirement.location.line - 1].lstrip(" "))
        assert len({criterion.number for criterion in requirement.criteria}) == len(requirement.criteria)
        for criterion in requirement.criteria:
            assert re.match(r"\d+\.", lines[criterion.location.line - 1])
    assert error_lines(errors) == sorted(error_lines(errors))
    assert all(1 <= line <= line_count for line in error_lines(errors))

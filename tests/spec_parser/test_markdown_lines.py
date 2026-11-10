import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.models import ErrorKind, Location
from revenant.spec_parser.markdown_lines import LineKind, MarkdownLine, classify_lines

TEXT, FENCE_OPEN, CODE, FENCE_CLOSE, COMMENT = LineKind.TEXT, LineKind.FENCE_OPEN, LineKind.CODE, LineKind.FENCE_CLOSE, LineKind.COMMENT


def kinds(*lines: str) -> list[LineKind]:
    classified, errors = classify_lines("\n".join(lines), "doc.md", ErrorKind.SPEC_SYNTAX)
    assert errors == []
    return [line.kind for line in classified]


def test_every_line_is_classified_with_its_number_and_text() -> None:
    classified, errors = classify_lines("# Title\n\n```python\nx = 1\n```\n<!-- note -->\ntext", "doc.md", ErrorKind.SPEC_SYNTAX)

    assert errors == []
    assert classified == [
        MarkdownLine(1, "# Title", TEXT),
        MarkdownLine(2, "", TEXT),
        MarkdownLine(3, "```python", FENCE_OPEN, "python", 0),
        MarkdownLine(4, "x = 1", CODE, "python", 0),
        MarkdownLine(5, "```", FENCE_CLOSE, "python", 0),
        MarkdownLine(6, "<!-- note -->", COMMENT),
        MarkdownLine(7, "text", TEXT),
    ]


@pytest.mark.parametrize(
    "opening, info, indent",
    [
        ("```python", "python", 0),
        ("```python title='x'", "python", 0),
        ("```  python", "python", 0),
        ("~~~python", "python", 0),
        ("````", "", 0),
        ("```", "", 0),
        ("   ```mermaid", "mermaid", 3),
        ("```Python", "Python", 0),
    ],
)
def test_fence_openings_record_the_first_info_word_and_the_indent(opening: str, info: str, indent: int) -> None:
    closing = opening.strip()[0] * 4
    classified, _ = classify_lines(f"{opening}\nbody\n{closing}", "doc.md", ErrorKind.SPEC_SYNTAX)

    assert [(line.kind, line.info, line.indent) for line in classified] == [(FENCE_OPEN, info, indent), (CODE, info, indent), (FENCE_CLOSE, info, indent)]


@pytest.mark.parametrize(
    "lines, expected",
    [
        (["```", "~~~", "```"], [FENCE_OPEN, CODE, FENCE_CLOSE]),
        (["~~~", "```", "~~~"], [FENCE_OPEN, CODE, FENCE_CLOSE]),
        (["````", "```", "````"], [FENCE_OPEN, CODE, FENCE_CLOSE]),
        (["```", "`````", "after"], [FENCE_OPEN, FENCE_CLOSE, TEXT]),
        (["```", "```   ", "after"], [FENCE_OPEN, FENCE_CLOSE, TEXT]),
        (["```", "   ```", "after"], [FENCE_OPEN, FENCE_CLOSE, TEXT]),
        (["```", "    ```", "```"], [FENCE_OPEN, CODE, FENCE_CLOSE]),
        (["```", "``` text", "```"], [FENCE_OPEN, CODE, FENCE_CLOSE]),
        (["    ```", "text"], [TEXT, TEXT]),
        (["``", "text"], [TEXT, TEXT]),
    ],
)
def test_fence_closing_rules(lines: list[str], expected: list[LineKind]) -> None:
    assert kinds(*lines) == expected


@pytest.mark.parametrize(
    "lines, expected",
    [
        (["<!-- one line -->", "text"], [COMMENT, TEXT]),
        (["<!--", "hidden", "-->", "text"], [COMMENT, COMMENT, COMMENT, TEXT]),
        (["  <!-- indented", "end -->", "text"], [COMMENT, COMMENT, TEXT]),
        (["<!--", "```", "-->", "text"], [COMMENT, COMMENT, COMMENT, TEXT]),
        (["```", "<!--", "```", "text"], [FENCE_OPEN, CODE, FENCE_CLOSE, TEXT]),
        (["text <!-- inline -->", "text"], [TEXT, TEXT]),
        (["<!-->", "still a comment", "-->"], [COMMENT, COMMENT, COMMENT]),
    ],
)
def test_comment_rules(lines: list[str], expected: list[LineKind]) -> None:
    assert kinds(*lines) == expected


@pytest.mark.parametrize("error_kind", [ErrorKind.SPEC_SYNTAX, ErrorKind.DESIGN_SYNTAX])
def test_an_unclosed_fence_is_an_error_at_its_opening_line_with_the_given_kind(error_kind: ErrorKind) -> None:
    classified, errors = classify_lines("text\n```python\nx = 1", "doc.md", error_kind)

    assert [line.kind for line in classified] == [TEXT, FENCE_OPEN, CODE]
    assert [(error.kind, error.location) for error in errors] == [(error_kind, Location(file="doc.md", line=2))]
    assert errors[0].message == "The code block opened on line 2 is never closed."


def test_an_unclosed_comment_is_an_error_at_its_opening_line() -> None:
    _, errors = classify_lines("text\n\n<!-- start\nmore", "doc.md", ErrorKind.SPEC_SYNTAX)

    assert [(error.location.line, error.message) for error in errors] == [(3, "The HTML comment opened on line 3 is never closed.")]  # type: ignore[union-attr]


def test_stray_carriage_returns_are_dropped() -> None:
    classified, _ = classify_lines("a\r\n```\r\nb\r\n```\r\n", "doc.md", ErrorKind.SPEC_SYNTAX)

    assert [line.text for line in classified] == ["a", "```", "b", "```", ""]


line_pieces = st.sampled_from(["text", "", "```", "```python", "~~~", "````", "<!--", "-->", "<!-- x -->", "  ```", "    ```"])


@settings(deadline=None)
@given(st.lists(line_pieces, max_size=30))
def test_classification_keeps_every_line_and_balances_fences(lines: list[str]) -> None:
    classified, errors = classify_lines("\n".join(lines), "doc.md", ErrorKind.SPEC_SYNTAX)

    assert [line.text for line in classified] == (lines or [""])
    assert [line.number for line in classified] == list(range(1, len(classified) + 1))
    depth = 0
    for line in classified:
        if line.kind is FENCE_OPEN:
            assert depth == 0
            depth = 1
        elif line.kind is FENCE_CLOSE:
            assert depth == 1
            depth = 0
        elif line.kind is CODE:
            assert depth == 1
        else:
            assert depth == 0
    assert (depth == 1) == any("code block" in error.message for error in errors)

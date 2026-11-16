import ast
import hashlib

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.code_scanner.tags import definition_tags, read_comment_tags, read_implements_imports
from revenant.fixes.source_patching import (
    PatchError,
    content_sha256,
    replace_lines,
    replace_signature,
    signature_span,
    statement_range,
    statements_own_their_lines,
)

PARAMETERS = ["a: int", "b: str = 'x'", "c=1", "d: list[int] = []", "e=lookup[0:1]", "f"]
RETURNS = [None, "int", "dict[str, int]", "tuple[int, lambda: 1]"]
DECORATORS = ["@cache", "@wrap(level=2)", "@wrap(\n    level=3,\n)"]
PREFIX_LINES = ["x = 1", "# a note", ""]
SUFFIX_LINES = ["y = 2", "", "# done"]


def function_named(text: str, name: str) -> ast.FunctionDef | ast.AsyncFunctionDef:
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(f"no function named {name!r} in the text")


def tag_references(text: str, name: str) -> list[tuple[str | None, str]]:
    node = function_named(text, name)
    tags = definition_tags(node, read_implements_imports(ast.parse(text)), read_comment_tags(text, "add.py"), "add.py")
    return [(reference.spec, reference.requirement_id) for reference in tags.references]


def signature_lines(parameters: list[str], returns: str | None, is_async: bool, wrapped: bool, indent: str) -> list[str]:
    prefix = "async " if is_async else ""
    tail = ")" if returns is None else f") -> {returns}"
    head = f"{indent}{prefix}def add("
    if not wrapped:
        return [f"{head}{', '.join(parameters)}{tail}:"]
    return [head, *(f"{indent}    {parameter}," for parameter in parameters), f"{indent}{tail}:"]


def ordered(parameters: list[str]) -> list[str]:
    """Put the parameters without defaults first, because Python requires it."""
    return sorted(parameters, key=lambda parameter: "=" in parameter)


# Signature span and replacement (11.2)


def test_a_multi_line_signature_is_replaced_and_the_lines_around_it_stay() -> None:
    text = (
        "import os\n\n\n"
        "def add(\n"
        "    name: str,\n"
        "    count=data[0:2],\n"
        ") -> None:\n"
        '    """Add one candy."""\n'
        "    return None\n\n\n"
        "x = 1\n"
    )

    patched = replace_signature(text, function_named(text, "add"), "def add(name: str, count: int = 2) -> None:")

    assert patched == (
        "import os\n\n\n"
        "def add(name: str, count: int = 2) -> None:\n"
        '    """Add one candy."""\n'
        "    return None\n\n\n"
        "x = 1\n"
    )


def test_the_span_ends_at_the_colon_after_the_return_annotation_not_at_a_colon_inside_brackets() -> None:
    text = "def eat(items=stock[0:2]) -> dict[str, lambda: int]:\n    return {}\n"

    start, end = signature_span(text, function_named(text, "eat"))

    assert text[start:end] == "def eat(items=stock[0:2]) -> dict[str, lambda: int]:"
    assert replace_signature(text, function_named(text, "eat"), "def eat(items: list[int]) -> None:") == (
        "def eat(items: list[int]) -> None:\n    return {}\n"
    )


def test_async_and_the_indentation_before_def_are_kept_and_the_span_starts_at_def() -> None:
    text = "class Api:\n    async def fetch(self, limit: int) -> list[str]:\n        return []\n"
    node = function_named(text, "fetch")

    start, end = signature_span(text, node)

    assert text[start:end] == "def fetch(self, limit: int) -> list[str]:"
    assert replace_signature(text, node, "def fetch(self, limit: str) -> list[str]:") == (
        "class Api:\n    async def fetch(self, limit: str) -> list[str]:\n        return []\n"
    )


def test_continuation_lines_keep_the_indentation_the_caller_wrote() -> None:
    text = "class Api:\n    def fetch(self, limit: int) -> None:\n        return None\n"
    replacement = "def fetch(\n        self,\n        limit: str,\n    ) -> None:"

    assert replace_signature(text, function_named(text, "fetch"), replacement) == (
        "class Api:\n    def fetch(\n        self,\n        limit: str,\n    ) -> None:\n        return None\n"
    )


def test_decorators_and_the_docstring_are_unchanged() -> None:
    text = (
        "@cache\n"
        "@wrap(\n"
        "    level=2,\n"
        ")\n"
        "def load(path: str) -> str:\n"
        '    """Load a file:\n'
        '    keep the colon: here."""\n'
        "    return path\n"
    )

    patched = replace_signature(text, function_named(text, "load"), "def load(path: bytes) -> bytes:")

    assert patched == text.replace("def load(path: str) -> str:", "def load(path: bytes) -> bytes:")


def test_a_spec_tag_on_the_first_line_of_a_multi_line_signature_survives_the_patch() -> None:
    text = "def add(  # spec: candy-ledger/REQ-1.1\n    name: str,\n) -> None:\n    return None\n"

    patched = replace_signature(text, function_named(text, "add"), "def add(\n    name: bytes,\n) -> None:")

    assert patched == "def add(  # spec: candy-ledger/REQ-1.1\n    name: bytes,\n) -> None:\n    return None\n"
    assert tag_references(text, "add") == [("candy-ledger", "REQ-1.1")]
    assert tag_references(patched, "add") == [("candy-ledger", "REQ-1.1")]


def test_comments_inside_the_old_signature_move_to_the_new_first_line() -> None:
    text = "def add(\n    name: str,  # the name\n) -> None:\n    return None\n"

    patched = replace_signature(text, function_named(text, "add"), "def add(name: str) -> None:")

    assert patched == "def add(name: str) -> None:  # the name\n    return None\n"


@pytest.mark.parametrize(
    "replacement",
    [
        "class Add:",
        "async def add():",
        "def add()",
        "def add(:",
        "def add(x, x):",
        "def add(): pass:",
        "def add():\n    pass:",
        "def add():\n    pass\nclass Other:",
    ],
)
def test_a_replacement_that_is_not_exactly_one_def_header_is_refused(replacement: str) -> None:
    text = "def add():\n    return None\n"

    with pytest.raises(PatchError):
        replace_signature(text, function_named(text, "add"), replacement)


def test_a_node_whose_line_has_no_def_is_a_patch_error() -> None:
    other = "def add():\n    return None\n"

    with pytest.raises(PatchError, match="no `def` keyword on line 1"):
        replace_signature("x = 1\n", function_named(other, "add"), "def add():")


# Field lines (11.2)


def test_replace_lines_replaces_inserts_and_deletes_whole_lines() -> None:
    text = "a\nb\nc\n"

    assert replace_lines(text, 2, 2, ["B1", "B2"]) == "a\nB1\nB2\nc\n"
    assert replace_lines(text, 1, 0, ["top"]) == "top\na\nb\nc\n"
    assert replace_lines(text, 4, 3, ["end"]) == "a\nb\nc\nend\n"
    assert replace_lines(text, 2, 2, []) == "a\nc\n"


def test_replace_lines_keeps_the_lack_of_a_final_newline_and_can_empty_the_text() -> None:
    assert replace_lines("a\nb", 2, 2, ["B"]) == "a\nB"
    assert replace_lines("a\n", 1, 1, []) == ""
    assert replace_lines("", 1, 0, ["x"]) == "x"


@pytest.mark.parametrize(
    ("first", "last", "lines"),
    [(3, 3, ["x"]), (1, 2, []), (2, 0, []), (0, 0, ["x"]), (1, 1, ["two\nlines"])],
)
def test_replace_lines_refuses_ranges_outside_the_text_and_lines_with_newlines(first: int, last: int, lines: list[str]) -> None:
    with pytest.raises(PatchError):
        replace_lines("a\n", first, last, lines)


def test_statement_range_counts_decorators_as_part_of_the_statement() -> None:
    function, field = ast.parse("@a\n@b(\n    1)\ndef f():\n    pass\nx: int = 1\n").body

    assert statement_range(function) == (1, 5)
    assert statement_range(field) == (6, 6)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("class A:\n    x: int\n    y: int\n", True),
        ("class A:\n    x: int = Field(\n        default=1)\n    y: int\n", True),
        ("class A: x: int\n", False),
        ("class A:\n    x: int; y: int\n", False),
    ],
)
def test_statements_own_their_lines_only_when_each_starts_on_a_line_of_its_own(source: str, expected: bool) -> None:
    class_node = ast.parse(source).body[0]
    assert isinstance(class_node, ast.ClassDef)

    assert statements_own_their_lines(class_node.body, class_node.lineno) is expected


def test_content_sha256_is_the_digest_of_the_utf8_bytes_of_the_text() -> None:
    assert content_sha256("ß = 1\n") == hashlib.sha256("ß = 1\n".encode("utf-8")).hexdigest()
    assert content_sha256("a\n") != content_sha256("a\r\n")


# Property: every line outside the patched span is identical (11.2)


@settings(deadline=None)
@given(
    st.booleans(),
    st.booleans(),
    st.booleans(),
    st.lists(st.sampled_from(DECORATORS), max_size=2),
    st.lists(st.sampled_from(PARAMETERS), max_size=3, unique=True),
    st.sampled_from(RETURNS),
    st.lists(st.sampled_from(PARAMETERS), max_size=3, unique=True),
    st.sampled_from(RETURNS),
    st.booleans(),
    st.lists(st.sampled_from(PREFIX_LINES), max_size=2),
    st.lists(st.sampled_from(SUFFIX_LINES), max_size=2),
)
def test_every_line_outside_the_patched_span_is_identical_before_and_after(
    nested: bool,
    is_async: bool,
    wrapped: bool,
    decorators: list[str],
    parameters: list[str],
    returns: str | None,
    new_parameters: list[str],
    new_returns: str | None,
    new_wrapped: bool,
    prefix: list[str],
    suffix: list[str],
) -> None:
    indent = "    " if nested else ""
    lines = list(prefix)
    if nested:
        lines.append("class Holder:")
    for decorator in decorators:
        lines.extend(f"{indent}{part}" for part in decorator.split("\n"))
    lines.extend(signature_lines(ordered(parameters), returns, is_async, wrapped, indent))
    lines.append(f"{indent}    return None")
    lines.extend(suffix)
    text = "\n".join(lines) + "\n"
    node = function_named(text, "add")
    replacement = "\n".join(signature_lines(ordered(new_parameters), new_returns, False, new_wrapped, indent))[len(indent) :]

    patched = replace_signature(text, node, replacement)

    _, end = signature_span(text, node)
    colon_row = text.count("\n", 0, end - 1) + 1
    before, after = text.split("\n"), patched.split("\n")
    assert after[: node.lineno - 1] == before[: node.lineno - 1]
    tail = len(before) - colon_row
    assert tail == 0 or after[-tail:] == before[-tail:]
    assert isinstance(function_named(patched, "add"), ast.AsyncFunctionDef) is is_async

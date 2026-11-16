"""Replace signatures and field lines in Python source text (Requirement 11.2).

A patch changes only the text it names. The signature span runs from the `def` keyword to the colon
that ends the signature, so decorators, docstrings and bodies keep their bytes. The functions take
LF-normalised text. Callers strip a BOM first and restore line endings when they write the file.
"""

import ast
import hashlib
import io
import tokenize
import warnings

from revenant.code_scanner.declarations import parse_python

OPENING_BRACKETS = frozenset({"(", "[", "{"})
CLOSING_BRACKETS = frozenset({")", "]", "}"})


class PatchError(Exception):
    """The text cannot be patched as asked, so no patch is produced."""


def content_sha256(text: str) -> str:
    """Return the SHA-256 hex digest of the UTF-8 bytes of `text`. Callers pass LF-normalised text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def signature_span(text: str, node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int]:
    """Return the character offsets of the signature of `node`: from its `def` keyword to the colon that ends it."""
    start, end, _ = _locate_signature(text, node)
    return start, end


def replace_signature(text: str, node: ast.FunctionDef | ast.AsyncFunctionDef, signature_text: str) -> str:
    """Return `text` with the signature of `node` replaced by `signature_text`.

    `signature_text` must be one `def` header: it starts with `def ` and ends with its colon. Its
    continuation lines carry the indentation the caller wants. The indentation before `def` and any
    `async` keyword stay as they were. Comments inside the old signature move to the end of the new
    first line, so a `# spec:` tag on the first line of a multi-line signature survives the patch.
    """
    _check_header(signature_text)
    start, end, comments = _locate_signature(text, node)
    if comments:
        first_line, separator, rest = signature_text.partition("\n")
        signature_text = f"{first_line}  {' '.join(comments)}{separator}{rest}"
    return text[:start] + signature_text + text[end:]


def replace_lines(text: str, first: int, last: int, lines: list[str]) -> str:
    """Return `text` with lines `first` to `last` replaced by `lines`.

    Lines are counted from 1, and both ends are inclusive. To insert before line `first`, pass
    `last = first - 1`. To delete, pass an empty `lines`. The result keeps the final newline of
    `text`, or the lack of one.
    """
    if any("\n" in line for line in lines):
        raise PatchError("each replacement line must hold a single line of text")
    current = _split_lines(text)
    if not (1 <= first <= len(current) + 1 and first - 1 <= last <= len(current)):
        raise PatchError(f"lines {first} to {last} are outside the text, which has {len(current)} lines")
    updated = [*current[: first - 1], *lines, *current[last:]]
    return _join_lines(updated, text.endswith("\n"))


def statement_range(node: ast.stmt) -> tuple[int, int]:
    """Return the first and last line of a statement. Decorators belong to the statement."""
    decorators = getattr(node, "decorator_list", [])
    first = min([node.lineno, *(decorator.lineno for decorator in decorators)])
    return first, node.end_lineno or node.lineno


def statements_own_their_lines(statements: list[ast.stmt], header_line: int) -> bool:
    """Return True when each statement starts below the header line and below the statement before it.

    Rewriting the lines of a statement that shares a line with another would also rewrite the other
    statement, so a field patch refuses such a body.
    """
    previous_last = header_line
    for statement in statements:
        first, last = statement_range(statement)
        if first <= previous_last:
            return False
        previous_last = last
    return True


def _locate_signature(text: str, node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[int, int, list[str]]:
    """Return the span of the signature and the comments inside it.

    tokenize reports the operators, so a colon inside brackets (in a default or an annotation) does
    not end the span. Tokens of the `def` line are found by their position, and the span starts at
    the `def` keyword, so an `async` keyword before it stays in place.
    """
    offsets = _line_offsets(text)
    start: int | None = None
    depth = 0
    comments: list[str] = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if start is None:
                if token.type == tokenize.NAME and token.string == "def" and token.start[0] == node.lineno:
                    start = _offset(offsets, token.start)
                continue
            if token.type == tokenize.COMMENT:
                comments.append(token.string)
            elif token.type == tokenize.OP:
                if token.string in OPENING_BRACKETS:
                    depth += 1
                elif token.string in CLOSING_BRACKETS:
                    depth -= 1
                elif token.string == ":" and depth == 0:
                    return start, _offset(offsets, token.end), comments
    except (tokenize.TokenError, SyntaxError) as error:
        raise PatchError(f"the text cannot be tokenized: {error}") from error
    if start is None:
        raise PatchError(f"no `def` keyword on line {node.lineno}")
    raise PatchError(f"the signature starting on line {node.lineno} has no colon")


def _check_header(signature_text: str) -> None:
    """Raise PatchError unless `signature_text` is one `def` header that ends with its colon.

    The parser accepts a repeated parameter name, which only the compiler rejects, so the header is compiled too.
    """
    if not signature_text.startswith("def ") or not signature_text.endswith(":"):
        raise PatchError("a replacement signature must start with `def ` and end with its colon")
    try:
        module = parse_python(f"{signature_text}\n    pass\n")
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(module, "<replacement signature>", "exec")
    except SyntaxError as error:
        raise PatchError(f"a replacement signature must be valid Python: {error.msg}") from error
    if len(module.body) != 1 or not isinstance(module.body[0], ast.FunctionDef):
        raise PatchError("a replacement signature must be exactly one `def` header")


def _line_offsets(text: str) -> list[int]:
    """Return the offset of the first character of each line. Index 0 is line 1."""
    offsets = [0]
    for line in text.split("\n")[:-1]:
        offsets.append(offsets[-1] + len(line) + 1)
    return offsets


def _offset(offsets: list[int], position: tuple[int, int]) -> int:
    row, column = position
    return offsets[row - 1] + column


def _split_lines(text: str) -> list[str]:
    """Return the lines of `text` without their newline characters. The final newline does not add a line."""
    if text == "":
        return []
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    return lines


def _join_lines(lines: list[str], final_newline: bool) -> str:
    if not lines:
        return ""
    joined = "\n".join(lines)
    return f"{joined}\n" if final_newline else joined

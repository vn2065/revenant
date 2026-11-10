"""Classify the lines of a Markdown file as text, fenced code or HTML comment.

Both spec parsers use this, so fenced code blocks and comments are recognised the same way
in `requirements.md` and `design.md`:

- A fence opens with up to three spaces, then three or more backticks or tildes, then an
  optional info string. It closes at a line of the same character, at least as long.
- A comment starts at a line beginning (after spaces) with `<!--` and ends at the line
  containing `-->`.
- An unclosed fence or comment is an error at its opening line.

A stray `\\r` at the end of a line is dropped.
"""

import re
from dataclasses import dataclass
from enum import Enum

from revenant.models import ErrorKind, Location, ScanError

_FENCE_OPEN = re.compile(r"( {0,3})(`{3,}|~{3,})(.*)")
_FENCE_CLOSE = re.compile(r" {0,3}(`+|~+)[ \t]*")
_COMMENT_OPEN = "<!--"
_COMMENT_CLOSE = "-->"


class LineKind(Enum):
    TEXT = "text"
    FENCE_OPEN = "fence_open"
    CODE = "code"
    FENCE_CLOSE = "fence_close"
    COMMENT = "comment"


@dataclass(frozen=True)
class MarkdownLine:
    number: int
    text: str
    kind: LineKind
    info: str = ""
    """For fence and code lines: the first word of the opening fence's info string."""
    indent: int = 0
    """For fence and code lines: the number of spaces before the opening fence."""


def classify_lines(text: str, file: str, error_kind: ErrorKind) -> tuple[list[MarkdownLine], list[ScanError]]:
    """Classify every line of `text`. Errors use `error_kind` and locations in `file`."""
    lines: list[MarkdownLine] = []
    fence: tuple[str, str, int, int] | None = None  # marker, info, indent, opening line
    comment_line: int | None = None
    for number, raw_line in enumerate(text.split("\n"), start=1):
        line = raw_line.removesuffix("\r")
        if fence is not None:
            marker, info, indent, _ = fence
            if _closes_fence(line, marker):
                lines.append(MarkdownLine(number, line, LineKind.FENCE_CLOSE, info, indent))
                fence = None
            else:
                lines.append(MarkdownLine(number, line, LineKind.CODE, info, indent))
            continue
        if comment_line is not None:
            lines.append(MarkdownLine(number, line, LineKind.COMMENT))
            if _COMMENT_CLOSE in line:
                comment_line = None
            continue
        opening = _FENCE_OPEN.match(line)
        if opening:
            words = opening.group(3).split()
            fence = (opening.group(2), words[0] if words else "", len(opening.group(1)), number)
            lines.append(MarkdownLine(number, line, LineKind.FENCE_OPEN, fence[1], fence[2]))
            continue
        stripped = line.lstrip()
        if stripped.startswith(_COMMENT_OPEN):
            lines.append(MarkdownLine(number, line, LineKind.COMMENT))
            if _COMMENT_CLOSE not in stripped[len(_COMMENT_OPEN) :]:
                comment_line = number
            continue
        lines.append(MarkdownLine(number, line, LineKind.TEXT))

    errors = []
    if fence is not None:
        errors.append(_error(error_kind, file, fence[3], f"The code block opened on line {fence[3]} is never closed."))
    if comment_line is not None:
        errors.append(_error(error_kind, file, comment_line, f"The HTML comment opened on line {comment_line} is never closed."))
    return lines, errors


def _closes_fence(line: str, marker: str) -> bool:
    closing = _FENCE_CLOSE.fullmatch(line)
    return closing is not None and closing.group(1)[0] == marker[0] and len(closing.group(1)) >= len(marker)


def _error(kind: ErrorKind, file: str, line: int, message: str) -> ScanError:
    return ScanError(kind=kind, message=message, location=Location(file=file, line=line))

"""Unified diffs of a fix, with `a/` and `b/` paths and LF line endings (Requirement 11.4).

`difflib` does not mark a line that lacks a final newline. Git expects the marker
`\\ No newline at end of file` after such a line, so this module adds it.
"""

import difflib
from pathlib import PurePosixPath, PureWindowsPath

CONTEXT_LINES = 3
NO_NEWLINE_MARKER = "\\ No newline at end of file\n"


def unified_diff(path: str, before: str, after: str) -> str:
    """Return the unified diff from `before` to `after`, both LF-normalised, for the file at `path`.

    `path` is relative to the project root and uses forward slashes. The headers are `a/<path>`
    and `b/<path>`, and each hunk has three lines of context. The result is empty when the texts
    are equal.
    """
    if PurePosixPath(path).is_absolute() or PureWindowsPath(path).is_absolute() or "\\" in path:
        raise ValueError(f"a diff path must be relative to the project root and use forward slashes: {path!r}")
    lines = difflib.unified_diff(
        _lines_with_endings(before),
        _lines_with_endings(after),
        fromfile=f"a/{path}",
        tofile=f"b/{path}",
        n=CONTEXT_LINES,
    )
    return "".join(line if line.endswith("\n") else f"{line}\n{NO_NEWLINE_MARKER}" for line in lines)


def _lines_with_endings(text: str) -> list[str]:
    """Split LF text into lines that keep their newline. Only a last line without a newline lacks one."""
    pieces = text.split("\n")
    if pieces[-1] == "":
        pieces.pop()
        return [piece + "\n" for piece in pieces]
    return [piece + "\n" for piece in pieces[:-1]] + pieces[-1:]

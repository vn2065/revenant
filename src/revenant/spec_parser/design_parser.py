"""Parse the `## Interfaces` section of a Kiro `design.md` into interface declarations.

Each fenced `python` block in the section must follow an `Implements:` line naming the
requirement IDs it implements. Every top-level function and class in a block, and every
method of such a class, becomes an `InterfaceDeclaration` located at its line in
`design.md`. Shapes are built by `code_scanner.declarations`, the same code that reads the
project's source, so both sides of a comparison are normalised identically.

As in the requirements parser, nothing is guessed: misplaced or malformed `Implements:`
lines, `python` blocks without one, invalid Python and duplicate names are `design_syntax`
errors.
"""

import ast
import re
from dataclasses import dataclass, field

from revenant.code_scanner.declarations import extract_class, extract_signature, parse_python
from revenant.models import ClassShape, ErrorKind, FunctionSignature, InterfaceDeclaration, Location, ScanError
from revenant.runtime import REQUIREMENT_ID_PATTERN, implements
from revenant.spec_parser.markdown_lines import LineKind, MarkdownLine, classify_lines

_LEVEL_1_OR_2_HEADING = re.compile(r" {0,3}#{1,2}(?:[ \t].*)?")
_INTERFACES_HEADING = re.compile(r" {0,3}## Interfaces[ \t]*")
_IMPLEMENTS = "Implements:"
_PYTHON_INFO = "python"


@dataclass
class _Pending:
    ids: tuple[str, ...]
    line: int


@dataclass
class _Block:
    ids: tuple[str, ...]
    fence_line: int
    indent: int
    body: list[str] = field(default_factory=list)


@implements(
    "drift-detector-core/REQ-2.1",
    "drift-detector-core/REQ-2.2",
    "drift-detector-core/REQ-2.3",
    "drift-detector-core/REQ-2.4",
    "drift-detector-core/REQ-2.6",
    "drift-detector-core/REQ-2.7",
)
def parse_design(text: str, file: str, spec_name: str, known_ids: frozenset[str]) -> tuple[list[InterfaceDeclaration], list[ScanError]]:
    """Parse design.md text into the declarations of its `## Interfaces` section.

    `known_ids` are the IDs the spec's requirements.md defines; `Implements:` may only name
    those. Declarations are returned in file order and errors sorted by line.
    """
    lines, block_errors = classify_lines(text, file, ErrorKind.DESIGN_SYNTAX)
    parser = _DesignParser(file, spec_name, known_ids)
    for line in lines:
        parser.feed(line)
    parser.finish()
    # Errors are in line order without sorting. The parser reports each problem no later
    # than the next line that could hold another one: a pending `Implements:` is reported
    # before anything after it, and block errors come from lines inside the block. An
    # unclosed fence or comment swallows every later line, so nothing can follow it.
    return parser.declarations, [*parser.errors, *block_errors]


class _DesignParser:
    def __init__(self, file: str, spec_name: str, known_ids: frozenset[str]) -> None:
        self.file = file
        self.spec_name = spec_name
        self.known_ids = known_ids
        self.declarations: list[InterfaceDeclaration] = []
        self.errors: list[ScanError] = []
        self.declared_lines: dict[str, int] = {}
        self.in_section = False
        self.pending: _Pending | None = None
        self.block: _Block | None = None

    def feed(self, line: MarkdownLine) -> None:
        if line.kind is LineKind.TEXT:
            self._text(line)
        elif line.kind is LineKind.FENCE_OPEN:
            self._fence_open(line)
        elif line.kind is LineKind.CODE:
            if self.block is not None:
                self.block.body.append(_remove_indent(line.text, self.block.indent))
        elif line.kind is LineKind.FENCE_CLOSE:
            if self.block is not None:
                self._finish_block(line.number)
                self.block = None
        # Comment lines are invisible, like blank lines.

    def finish(self) -> None:
        self._drop_pending()

    def _text(self, line: MarkdownLine) -> None:
        if _LEVEL_1_OR_2_HEADING.fullmatch(line.text):
            self._drop_pending()
            self.in_section = _INTERFACES_HEADING.fullmatch(line.text) is not None
        elif line.text.startswith(_IMPLEMENTS):
            if not self.in_section:
                self._error(line.number, "`Implements:` lines belong in the `## Interfaces` section; outside it they are not read.")
                return
            self._drop_pending()
            self.pending = self._read_ids(line)
        elif line.text.strip():
            self._drop_pending()

    def _fence_open(self, line: MarkdownLine) -> None:
        if not (self.in_section and line.info == _PYTHON_INFO):
            self._drop_pending()
            return
        if self.pending is None:
            self._error(line.number, "This python block has no `Implements:` line before it.")
            ids: tuple[str, ...] = ()
        else:
            ids = self.pending.ids
        self.pending = None
        self.block = _Block(ids=ids, fence_line=line.number, indent=line.indent)

    def _read_ids(self, line: MarkdownLine) -> _Pending:
        items = [item.strip() for item in line.text.removeprefix(_IMPLEMENTS).split(",")]
        if not any(items):
            self._error(line.number, "This `Implements:` line lists no requirement IDs.")
            return _Pending(ids=(), line=line.number)
        ids: list[str] = []
        for item in items:
            if REQUIREMENT_ID_PATTERN.fullmatch(item) is None:
                self._error(line.number, f"`Implements:` names a malformed requirement ID {item!r}; expected REQ-<number>[.<number>...].")
            elif item not in self.known_ids:
                self._error(line.number, f"`Implements:` names {item}, which this spec's requirements.md does not define.")
            elif item not in ids:
                ids.append(item)
        return _Pending(ids=tuple(ids), line=line.number)

    def _drop_pending(self) -> None:
        if self.pending is not None:
            self._error(self.pending.line, "`Implements:` must be followed by a ```python block.")
            self.pending = None

    def _finish_block(self, closing_line: int) -> None:
        assert self.block is not None
        block = self.block
        first_line, last_line = block.fence_line + 1, closing_line - 1
        try:
            module = parse_python("\n".join(block.body))
        except SyntaxError as error:
            line = min(block.fence_line + (error.lineno or 1), max(first_line, last_line))
            self._error(line, f"Invalid Python in this interface block: {error.msg}.")
            return
        except ValueError as error:
            self._error(first_line, f"Invalid Python in this interface block: {error}.")
            return
        if not block.ids:
            return
        for node in module.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._declare(node.name, extract_signature(node), block, node.lineno, first_line, last_line)
            elif isinstance(node, ast.ClassDef):
                self._declare(node.name, extract_class(node), block, node.lineno, first_line, last_line)
                for statement in node.body:
                    if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        self._declare(f"{node.name}.{statement.name}", extract_signature(statement), block, statement.lineno, first_line, last_line)

    def _declare(self, qualified_name: str, shape: FunctionSignature | ClassShape, block: _Block, block_line: int, first_line: int, last_line: int) -> None:
        line = block.fence_line + block_line
        first_declared = self.declared_lines.get(qualified_name)
        if first_declared is not None:
            self._error(line, f"`{qualified_name}` is declared twice in this design, on lines {first_declared} and {line}.")
            return
        self.declared_lines[qualified_name] = line
        self.declarations.append(
            InterfaceDeclaration(
                spec=self.spec_name,
                requirement_ids=block.ids,
                qualified_name=qualified_name,
                shape=shape,
                location=Location(file=self.file, line=line),
                block_first_line=first_line,
                block_last_line=last_line,
            )
        )

    def _error(self, line: int, message: str) -> None:
        self.errors.append(ScanError(kind=ErrorKind.DESIGN_SYNTAX, message=message, location=Location(file=self.file, line=line)))


def _remove_indent(text: str, indent: int) -> str:
    """Remove up to `indent` leading spaces, as Markdown does for an indented fence's body."""
    removable = len(text) - len(text.lstrip(" "))
    return text[min(removable, indent) :]

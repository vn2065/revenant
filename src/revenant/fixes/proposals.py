"""Build and verify the `code` fix proposal for a HAUNTED finding (Requirements 11.1 to 11.3, 11.5 and 11.6).

The proposal rewrites the signature of a function or method, or the name and the field lines of a
class, so that the code matches the declaration in `design.md`. No function body changes, and a class
body changes only in its field lines (11.2). The patched file is parsed again, the same definition is
extracted, and the extracted shape must compare equal to the declaration. A plan that fails that check
is never returned (11.5).
"""

import ast
import builtins
import io
import re
import tokenize

from revenant.code_scanner.declarations import extract_class, extract_signature, parse_python
from revenant.code_scanner.rendering import render_field, render_signature
from revenant.drift.comparison import compare_shapes
from revenant.fixes.source_patching import (
    PatchError,
    content_sha256,
    replace_lines,
    replace_signature,
    statement_range,
    statements_own_their_lines,
)
from revenant.fixes.unified_diff import unified_diff
from revenant.models import (
    ClassShape,
    Direction,
    DifferenceKind,
    Finding,
    FixPlan,
    FixProposal,
    FunctionSignature,
    ModelField,
    ModelKind,
    Pairing,
    SourceFile,
    Status,
)
from revenant.runtime import implements

RENAME_NOTE = "The function body and callers may still use the old name."
RENAMING_KINDS = frozenset({DifferenceKind.NAME, DifferenceKind.PARAMETER_NAME, DifferenceKind.PARAMETER_EXTRA_IN_CODE})
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


class FixError(Exception):
    """A proposal failed its own check. The engine reports it as an internal error (exit 2)."""


class FixUnavailable(Exception):
    """The code has a layout that a code proposal does not rewrite. Nothing failed, so no proposal is offered."""


def code_fix_plan(finding: Finding, pairing: Pairing, code_source: SourceFile) -> FixPlan:
    """Return the `code` plan for a HAUNTED finding: the code rewritten to match the declaration.

    Raises:
        ValueError: the finding is not HAUNTED, or the element and the source file do not match.
        FixUnavailable: the code has a layout that this rewrite does not handle.
        FixError: the rewritten code fails its check.
    """
    element = pairing.element
    if finding.status is not Status.HAUNTED or element is None:
        raise ValueError("a code proposal needs a HAUNTED finding with a paired code element")
    if code_source.path != element.file:
        raise ValueError(f"the source {code_source.path!r} is not the file of the element, {element.file!r}")
    text = code_source.text
    module = _parse(text)
    path = _element_path(module, element.qualified_name, element.location.line)
    declared = pairing.declaration.shape
    if isinstance(declared, FunctionSignature):
        patched, sources = _patch_function(text, _node_at(module, path), declared)
    else:
        patched, sources = _patch_class(text, _node_at(module, path), declared, element.shape)
    _verify(patched, path, declared)
    # The diff must match the bytes on disk, so a BOM that the text does not hold goes back in front of
    # both texts. Line endings are left as LF: `git apply` accepts LF diff lines against a CRLF file.
    bom = "\ufeff" if code_source.has_bom else ""
    proposal = FixProposal(
        finding_id=finding.id,
        direction=Direction.CODE,
        target_file=element.file,
        diff=unified_diff(element.file, bom + text, bom + patched),
        notes=_notes(finding, _unresolved_names(module, sources)),
    )
    return FixPlan(proposal=proposal, patched_text=patched, base_sha256=content_sha256(text))


@implements("drift-detector-core/REQ-11.1", "drift-detector-core/REQ-11.2")
def propose_fixes(finding: Finding, pairing: Pairing, design_source: SourceFile, code_source: SourceFile) -> tuple[FixPlan, FixPlan]:
    """Return the code plan and the spec plan for a HAUNTED finding (Requirements 11.1 and 11.2).

    Raises:
        FixUnavailable: one side has no proposal. The message names the side.
        FixError: a plan fails its check. The engine reports it as an internal error.
    """
    try:
        code = code_fix_plan(finding, pairing, code_source)
    except FixUnavailable as error:
        raise FixUnavailable(f"No code proposal: {error}") from error
    try:
        spec = spec_fix_plan(finding, pairing, design_source)
    except FixUnavailable as error:
        raise FixUnavailable(f"No spec proposal: {error}") from error
    return code, spec


def spec_fix_plan(finding: Finding, pairing: Pairing, design_source: SourceFile) -> FixPlan:
    """Return the `spec` plan for a HAUNTED finding: the declaration in design.md rewritten to match the code.

    Only the lines of the declaration's Python block change. The text around the block stays as it was.

    Raises:
        ValueError: the finding is not HAUNTED, or the design file is not the one that holds the declaration.
        FixUnavailable: the declaration has a layout this rewrite does not handle.
        FixError: the rewritten block fails its check.
    """
    element = pairing.element
    declaration = pairing.declaration
    if finding.status is not Status.HAUNTED or element is None:
        raise ValueError("a spec proposal needs a HAUNTED finding with a paired code element")
    if design_source.path != declaration.location.file:
        raise ValueError(f"the source {design_source.path!r} is not the file of the declaration, {declaration.location.file!r}")
    text = design_source.text
    first, last = declaration.block_first_line, declaration.block_last_line
    fence = _indent_of(text, first - 1)
    fence_width = len(fence)
    body = "\n".join(_dedent(line, fence_width) for line in _line_range(text, first, last))
    module = _parse(body)
    path = _element_path(module, declaration.qualified_name, declaration.location.line - (first - 1))
    target, current = element.shape, declaration.shape
    if isinstance(target, FunctionSignature):
        if not isinstance(current, FunctionSignature):
            raise FixError("the declaration and the code element are not both functions")
        patched_body, _ = _patch_function(body, _node_at(module, path), target)
    else:
        if not isinstance(current, ClassShape):
            raise FixError("the declaration and the code element are not both classes")
        patched_body, _ = _patch_class(body, _node_at(module, path), target, current)
    _verify(patched_body, path, target)
    bom = "\ufeff" if design_source.has_bom else ""
    patched = replace_lines(text, first, last, [f"{fence}{line}" if line else line for line in patched_body.split("\n")])
    proposal = FixProposal(
        finding_id=finding.id,
        direction=Direction.SPEC,
        target_file=declaration.location.file,
        diff=unified_diff(declaration.location.file, bom + text, bom + patched),
    )
    return FixPlan(proposal=proposal, patched_text=patched, base_sha256=content_sha256(text))


def _dedent(line: str, width: int) -> str:
    """Remove up to `width` leading spaces, as Markdown does for an indented fence."""
    return line[min(len(line) - len(line.lstrip(" ")), width) :]


def _line_range(text: str, first: int, last: int) -> list[str]:
    return text.split("\n")[first - 1 : last]


def _patch_function(text: str, node: ast.stmt, declared: FunctionSignature) -> tuple[str, list[str]]:
    """Replace the signature with the declared one. The code's `async` and its indentation stay."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        raise FixError("the paired element is not a function")
    indent = _indent_of(text, node.lineno)
    try:
        rendered = render_signature(declared.model_copy(update={"is_async": False}), indent)
        replacement = rendered[len(indent) :]
        patched = replace_signature(text, node, replacement)
    except (PatchError, ValueError) as error:
        raise FixUnavailable(str(error)) from error
    return patched, [f"{replacement}\n    pass\n"]


def _patch_class(
    text: str,
    node: ast.stmt,
    declared: ClassShape,
    code: FunctionSignature | ClassShape,
) -> tuple[str, list[str]]:
    """Rename the class if its name differs, then fix its field lines: delete extra ones, replace changed ones, insert missing ones."""
    if not isinstance(node, ast.ClassDef) or not isinstance(code, ClassShape):
        raise FixError("the paired element is not a class")
    operations: list[tuple[int, int, list[str]]] = []
    sources: list[str] = []
    if declared.name != code.name:
        operations.append((node.lineno, node.lineno, [_renamed_class_line(text, node.lineno, code.name, declared.name)]))
    declared_fields = _fields_by_name(declared)
    code_fields = _fields_by_name(code)
    missing = [field for name, field in declared_fields.items() if name not in code_fields]
    extra = [name for name in code_fields if name not in declared_fields]
    changed = [name for name in code_fields if name in declared_fields and code_fields[name] != declared_fields[name]]
    if missing and code.data_model is None:
        raise FixUnavailable(
            f"`{code.name}` is not a model in its own text. Making it one would add a base class or a decorator, "
            "which a proposal does not write."
        )
    if code.data_model is not None and (missing or extra or changed):
        if not statements_own_their_lines(node.body, node.lineno):
            raise FixUnavailable(f"a statement in `{code.name}` shares a line with another, so its fields cannot be rewritten safely")
        kind = code.data_model.kind
        statements = _field_statements(node)
        body_indent = _indent_of(text, statement_range(node.body[0])[0])
        # When every statement of the body is an extra field, the last one becomes `pass`, so the class stays valid.
        keeps_a_body = bool(missing) or len(extra) < len(node.body)
        for index, name in enumerate(extra):
            first, last = statement_range(_statement_for(statements, name))
            is_last = index == len(extra) - 1
            operations.append((first, last, [] if keeps_a_body or not is_last else [f"{body_indent}pass"]))
        for name in changed:
            first, last = statement_range(_statement_for(statements, name))
            rendered = _render(declared_fields[name], kind)
            comments = _comments_between(text, first, last)
            operations.append((first, last, [f"{body_indent}{rendered}{_comment_suffix(comments)}"]))
            sources.append(rendered)
        if missing:
            rendered_lines = [_render(field, kind) for field in missing]
            sources.extend(rendered_lines)
            operations.append(_insertion(node, statements, code_fields, [f"{body_indent}{line}" for line in rendered_lines]))
    return _apply(text, operations), sources


def _render(field: ModelField, kind: ModelKind) -> str:
    try:
        return render_field(field, kind)
    except ValueError as error:
        raise FixUnavailable(str(error)) from error


def _insertion(
    node: ast.ClassDef,
    statements: dict[str, ast.AnnAssign],
    code_fields: dict[str, ModelField],
    lines: list[str],
) -> tuple[int, int, list[str]]:
    """Place missing fields after the last code field, else after a docstring, else before the first statement."""
    existing = [statements[name] for name in code_fields if name in statements]
    if existing:
        _, end = statement_range(max(existing, key=lambda statement: statement.lineno))
        return end + 1, end, lines
    first_statement = node.body[0]
    if _is_docstring(first_statement):
        _, end = statement_range(first_statement)
        return end + 1, end, lines
    first, _ = statement_range(first_statement)
    return first, first - 1, lines


def _is_docstring(statement: ast.stmt) -> bool:
    return isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Constant) and isinstance(statement.value.value, str)


def _statement_for(statements: dict[str, ast.AnnAssign], name: str) -> ast.AnnAssign:
    statement = statements.get(name)
    if statement is None:
        raise FixError(f"the code has no field line for the field {name!r}")
    return statement


def _field_statements(node: ast.ClassDef) -> dict[str, ast.AnnAssign]:
    statements: dict[str, ast.AnnAssign] = {}
    for statement in node.body:
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            statements.setdefault(statement.target.id, statement)
    return statements


def _fields_by_name(shape: FunctionSignature | ClassShape) -> dict[str, ModelField]:
    if isinstance(shape, ClassShape) and shape.data_model is not None:
        return {field.name: field for field in shape.data_model.fields}
    return {}


def _renamed_class_line(text: str, line: int, old_name: str, new_name: str) -> str:
    pattern = re.compile(rf"^(\s*class\s+){re.escape(old_name)}\b")
    renamed, count = pattern.subn(lambda match: match.group(1) + new_name, _line(text, line), count=1)
    if count == 0:
        raise FixUnavailable(f"the class line {line} does not have a form that a rename can rewrite")
    return renamed


def _comments_between(text: str, first: int, last: int) -> list[str]:
    """Return the comments that start on lines `first` to `last`, so that a rewritten line keeps them."""
    return [
        token.string
        for token in tokenize.generate_tokens(io.StringIO(text).readline)
        if token.type == tokenize.COMMENT and first <= token.start[0] <= last
    ]


def _comment_suffix(comments: list[str]) -> str:
    return f"  {' '.join(comments)}" if comments else ""


def _apply(text: str, operations: list[tuple[int, int, list[str]]]) -> str:
    """Apply line operations from the bottom up, so that the line numbers of the rest stay valid."""
    for first, last, lines in sorted(operations, key=lambda operation: (operation[0], operation[1]), reverse=True):
        text = replace_lines(text, first, last, lines)
    return text


def _element_path(module: ast.Module, qualified_name: str, line: int) -> tuple[int, ...]:
    """Return the body indices that lead to a definition: one index for a top-level one, two for a method."""
    names = qualified_name.split(".")
    if len(names) == 1:
        index = _definition_index(module.body, names[0], line)
        if index is None:
            raise FixError(f"the code file has no definition named {names[0]!r}")
        return (index,)
    for top, statement in enumerate(module.body):
        if isinstance(statement, ast.ClassDef) and statement.name == names[0]:
            method = _definition_index(statement.body, names[1], line)
            if method is not None:
                return (top, method)
    raise FixError(f"the code file has no method {qualified_name!r}")


def _definition_index(body: list[ast.stmt], name: str, line: int) -> int | None:
    """Return the index of the definition named `name` that starts on `line`, else of the first one with that name."""
    matches = [index for index, statement in enumerate(body) if isinstance(statement, DEFINITIONS) and statement.name == name]
    if not matches:
        return None
    return next((index for index in matches if body[index].lineno == line), matches[0])


def _node_at(module: ast.Module, path: tuple[int, ...]) -> ast.stmt:
    try:
        node: ast.stmt = module.body[path[0]]
        for index in path[1:]:
            if not isinstance(node, ast.ClassDef):
                raise FixError("the path leads through a definition that is not a class")
            node = node.body[index]
    except IndexError as error:
        raise FixError("the path to the element does not exist in the code") from error
    return node


def _verify(patched: str, path: tuple[int, ...], declared: FunctionSignature | ClassShape) -> None:
    """Extract the same definition from the patched text. It must compare equal to the declaration (11.5)."""
    try:
        module = parse_python(patched)
    except SyntaxError as error:
        raise FixError(f"the patched code is not valid Python: {error.msg}") from error
    node = _node_at(module, path)
    extracted: FunctionSignature | ClassShape
    if isinstance(declared, FunctionSignature):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            raise FixError("the patched code no longer has a function where the element was")
        extracted = extract_signature(node)
    else:
        if not isinstance(node, ast.ClassDef):
            raise FixError("the patched code no longer has a class where the element was")
        extracted = extract_class(node)
    differences = compare_shapes(declared, extracted)
    if differences:
        kinds = ", ".join(difference.kind.value for difference in differences)
        raise FixError(f"the patched code still differs from the declaration: {kinds}")


def _parse(text: str) -> ast.Module:
    try:
        return parse_python(text)
    except SyntaxError as error:
        raise FixError(f"the code file is not valid Python: {error.msg}") from error


def _unresolved_names(module: ast.Module, sources: list[str]) -> list[str]:
    """Return the names that the new code uses without this module defining or importing them, and that are not builtins."""
    bound = _bound_names(module)
    used: set[str] = set()
    for source in sources:
        try:
            used.update(node.id for node in ast.walk(parse_python(source)) if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load))
        except SyntaxError as error:
            raise FixError(f"a rendered line is not valid Python: {error.msg}") from error
    return sorted(name for name in used if name not in bound and not hasattr(builtins, name))


def _bound_names(module: ast.Module) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(module):
        if isinstance(node, ast.Import):
            names.update(alias.asname or alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.update(alias.asname or alias.name for alias in node.names)
    for statement in module.body:
        if isinstance(statement, DEFINITIONS):
            names.add(statement.name)
        elif isinstance(statement, ast.Assign):
            names.update(target.id for target in statement.targets if isinstance(target, ast.Name))
        elif isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            names.add(statement.target.id)
    return names


def _notes(finding: Finding, unresolved: list[str]) -> tuple[str, ...]:
    notes: list[str] = []
    if any(difference.kind in RENAMING_KINDS for difference in finding.differences):
        notes.append(RENAME_NOTE)
    notes.extend(f"The patched code uses `{name}`, which this module neither defines nor imports." for name in unresolved)
    return tuple(notes)


def _indent_of(text: str, line: int) -> str:
    current = _line(text, line)
    return current[: len(current) - len(current.lstrip(" \t"))]


def _line(text: str, line: int) -> str:
    return text.split("\n")[line - 1]

"""Scan one Python file into code elements: the tagged declarations Revenant compares.

The scanner reads the file's text with `ast`. It never imports or runs the code. Only files
that passed the `REQ-` pre-filter in `project.py` reach it, so a file without any tag
cannot cause an error here. Tags come from `@implements` decorators and from `# spec:`
comments, both read by `tags.py`.

Scope: elements come from the module body only. That means top-level functions and
classes, and the functions defined directly in a top-level class body (methods).
Definitions nested in functions or classes, and definitions inside module-level `if`,
`try` or `with` blocks, are not elements.
"""

import ast

from revenant.code_scanner.declarations import extract_class, extract_signature, parse_python
from revenant.code_scanner.tags import DefinitionTags, attached_comment_line, definition_tags, read_comment_tags, read_implements_imports
from revenant.models import ClassShape, CodeElement, ErrorKind, FunctionSignature, Location, ScanError, ScanWarning, SourceFile, WarningKind
from revenant.runtime import implements

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
TRAILING_MESSAGE = "Spec comment at the end of a code line is not a tag. Put it on the def/class line or on its own line above the definition."


@implements("drift-detector-core/REQ-4.3", "drift-detector-core/REQ-4.4", "drift-detector-core/REQ-4.6")
def scan_source(source: SourceFile) -> tuple[list[CodeElement], list[ScanError]]:
    """Return the code elements of a Python file and the errors found while reading it.

    An element is produced for each tagged top-level function and tagged top-level class.
    A class element's shape includes all its methods. Every method of a tagged class gets
    an element named `Class.method`, and so does a tagged method of an untagged class. A
    method element carries only its own tags, so a method is never linked to a requirement
    through its class. Elements appear in source order.

    Tag errors are reported for every definition in the file that carries a tag, including
    those outside the scope, so that a malformed tag is never silently ignored. A file that
    is not valid Python gives no elements and one `python_syntax` error.
    """
    try:
        module = parse_python(source.text)
    except SyntaxError as error:
        location = Location(file=source.path, line=error.lineno or 1)
        return [], [ScanError(kind=ErrorKind.PYTHON_SYNTAX, message=f"This file is not valid Python: {error.msg}.", location=location)]

    imports = read_implements_imports(module)
    comments = read_comment_tags(source.text, source.path)
    tags: dict[ast.AST, DefinitionTags] = {}
    errors: list[ScanError] = []
    for node in ast.walk(module):
        if isinstance(node, _DEFINITIONS):
            tags[node] = definition_tags(node, imports, comments, source.path)
            errors.extend(tags[node].errors)

    elements: list[CodeElement] = []
    for node in module.body:
        if isinstance(node, _FUNCTIONS):
            if tags[node].tagged:
                elements.append(_element(source.path, node.name, extract_signature(node), tags[node], node))
        elif isinstance(node, ast.ClassDef):
            class_tags = tags[node]
            if class_tags.tagged:
                elements.append(_element(source.path, node.name, extract_class(node), class_tags, node))
            for statement in node.body:
                if isinstance(statement, _FUNCTIONS) and (class_tags.tagged or tags[statement].tagged):
                    qualified_name = f"{node.name}.{statement.name}"
                    elements.append(_element(source.path, qualified_name, extract_signature(statement), tags[statement], statement))

    errors.sort(key=_line_of)
    return elements, errors


def _element(
    file: str,
    qualified_name: str,
    shape: FunctionSignature | ClassShape,
    tags: DefinitionTags,
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
) -> CodeElement:
    """Build an element located at the `def` or `class` line, not at a decorator or comment."""
    return CodeElement(
        file=file,
        qualified_name=qualified_name,
        shape=shape,
        references=tags.references,
        location=Location(file=file, line=node.lineno),
        contracts=tags.contracts,
    )


def _line_of(error: ScanError) -> int:
    return error.location.line if error.location is not None else 0


@implements("drift-detector-core/REQ-19.1", "drift-detector-core/REQ-19.2", "drift-detector-core/REQ-19.6")
def unattached_comment_warnings(source: SourceFile) -> list[ScanWarning]:
    """Return a warning for each `# spec:` comment that names a `REQ-` ID and that no definition attaches to.

    The warning names the definition that follows the comment in the file, so that the DEAD hint
    of that definition can point at the comment (19.3). A comment at the end of a code line other
    than a `def` or `class` line gets the trailing-comment warning of Requirement 19.6 instead, with
    no definition name. A file that is not valid Python gives no warnings, because its syntax error
    is already reported.
    """
    try:
        module = parse_python(source.text)
    except SyntaxError:
        return []
    comments = read_comment_tags(source.text, source.path)
    if not comments:
        return []
    definitions = [node for node in ast.walk(module) if isinstance(node, _DEFINITIONS)]
    attached = {attached_comment_line(node, comments) for node in definitions}
    def_lines = {node.lineno for node in definitions}
    ordered = sorted(definitions, key=lambda node: node.lineno)
    names = _element_names(module)
    warnings: list[ScanWarning] = []
    for line in sorted(comments):
        if comments[line].trailing:
            if line not in def_lines:
                warnings.append(
                    ScanWarning(
                        kind=WarningKind.TRAILING_COMMENT,
                        message=f"{source.path}:{line}: {TRAILING_MESSAGE}",
                        location=Location(file=source.path, line=line),
                        definition=None,
                    )
                )
            continue
        if line in attached:
            continue
        following = next((node for node in ordered if node.lineno > line), None)
        if following is None:
            message = f"Unattached spec comment at {source.path}:{line}: no definition follows it"
            definition = None
        else:
            message = f"Unattached spec comment at {source.path}:{line}: a blank line or other code separates it from the definition"
            definition = names.get(following)
        warnings.append(
            ScanWarning(kind=WarningKind.UNATTACHED_COMMENT, message=message, location=Location(file=source.path, line=line), definition=definition)
        )
    return warnings


def _element_names(module: ast.Module) -> dict[ast.AST, str]:
    """Name each module-level definition, and each method of a top-level class, as its element is named."""
    names: dict[ast.AST, str] = {}
    for node in module.body:
        if isinstance(node, _DEFINITIONS):
            names[node] = node.name
        if isinstance(node, ast.ClassDef):
            for statement in node.body:
                if isinstance(statement, _FUNCTIONS):
                    names[statement] = f"{node.name}.{statement.name}"
    return names

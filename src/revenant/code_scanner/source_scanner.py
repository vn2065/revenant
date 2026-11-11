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
from revenant.code_scanner.tags import DefinitionTags, definition_tags, read_comment_tags, read_implements_imports
from revenant.models import ClassShape, CodeElement, ErrorKind, FunctionSignature, Location, ScanError, SourceFile
from revenant.runtime import implements

_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
_DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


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
    )


def _line_of(error: ScanError) -> int:
    return error.location.line if error.location is not None else 0

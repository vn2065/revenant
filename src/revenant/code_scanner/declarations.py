"""Turn `def` and `class` nodes into the shapes Revenant compares.

The same functions read the Python blocks in `design.md` and the project's source files,
so both sides of every comparison are built and normalised by one piece of code.
Annotations and defaults are stored as canonical text (see `annotations.py`).

Model fields are not read yet: `extract_class` returns `data_model=None` until task 3.1.
"""

import ast
import warnings

from revenant.code_scanner.annotations import canonical_annotation, canonical_default
from revenant.models import ClassShape, FunctionSignature, Parameter, ParameterKind
from revenant.runtime import implements


@implements("drift-detector-core/REQ-4.3")
def parse_python(source: str) -> ast.Module:
    """Parse Python source with `ast`, never running it.

    Warnings the compiler raises about the scanned code, such as an invalid escape
    sequence in a string, are suppressed: they concern the user's code, not the scan.

    Raises:
        SyntaxError: if the source is not valid Python, including source with a null
            character. The null check happens here so that every Python version reports
            the same error, with the line of the first null character.
    """
    null_index = source.find("\x00")
    if null_index != -1:
        line = source.count("\n", 0, null_index) + 1
        raise SyntaxError("source code cannot contain null characters", ("", line, None, None))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return ast.parse(source)


@implements("drift-detector-core/REQ-4.4")
def extract_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> FunctionSignature:
    """Return the signature of a function: name, parameters, return annotation and async.

    Decorators, the docstring and the body are not read.
    """
    arguments = node.args
    positional = [*arguments.posonlyargs, *arguments.args]
    positional_defaults: list[ast.expr | None] = [None] * (len(positional) - len(arguments.defaults))
    positional_defaults.extend(arguments.defaults)

    parameters = [
        _parameter(argument, ParameterKind.POSITIONAL_ONLY if index < len(arguments.posonlyargs) else ParameterKind.POSITIONAL_OR_KEYWORD, default)
        for index, (argument, default) in enumerate(zip(positional, positional_defaults, strict=True))
    ]
    if arguments.vararg is not None:
        parameters.append(_parameter(arguments.vararg, ParameterKind.VAR_POSITIONAL, None))
    parameters.extend(
        _parameter(argument, ParameterKind.KEYWORD_ONLY, default) for argument, default in zip(arguments.kwonlyargs, arguments.kw_defaults, strict=True)
    )
    if arguments.kwarg is not None:
        parameters.append(_parameter(arguments.kwarg, ParameterKind.VAR_KEYWORD, None))

    return FunctionSignature(
        name=node.name,
        parameters=tuple(parameters),
        return_annotation=_annotation(node.returns),
        is_async=isinstance(node, ast.AsyncFunctionDef),
    )


@implements("drift-detector-core/REQ-4.4", "drift-detector-core/REQ-4.5", "drift-detector-core/REQ-7.1", "drift-detector-core/REQ-7.2")
def extract_class(node: ast.ClassDef) -> ClassShape:
    """Return a class's name and the signatures of the methods defined directly in its body."""
    methods = tuple(extract_signature(statement) for statement in node.body if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)))
    return ClassShape(name=node.name, methods=methods)


def _parameter(argument: ast.arg, kind: ParameterKind, default: ast.expr | None) -> Parameter:
    return Parameter(
        name=argument.arg,
        kind=kind,
        annotation=_annotation(argument.annotation),
        default=None if default is None else canonical_default(default),
    )


def _annotation(node: ast.expr | None) -> str | None:
    return None if node is None else canonical_annotation(node)

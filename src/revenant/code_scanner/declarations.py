"""Turn `def` and `class` nodes into the shapes Revenant compares.

The same functions read the Python blocks in `design.md` and the project's source files,
so both sides of every comparison are built and normalised by one piece of code.
Annotations and defaults are stored as canonical text (see `annotations.py`).

Pydantic models and dataclasses also get their fields, read from the class body (task 3.1).
"""

import ast
import warnings

from revenant.code_scanner.annotations import canonical_annotation, canonical_default
from revenant.models import ClassShape, FunctionSignature, ModelField, ModelKind, ModelSchema, Parameter, ParameterKind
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
    """Return a class's name, its methods, and for a Pydantic model or dataclass its fields.

    Only fields written in the class body are read. Inherited fields are not.
    """
    methods = tuple(extract_signature(statement) for statement in node.body if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)))
    return ClassShape(name=node.name, data_model=_data_model(node), methods=methods)


_FIELD_FUNCTIONS = frozenset({"Field", "pydantic.Field", "field", "dataclasses.field"})


def _data_model(node: ast.ClassDef) -> ModelSchema | None:
    kind = _model_kind(node)
    if kind is None:
        return None
    fields = tuple(_model_field(statement) for statement in node.body if _is_model_field(statement))
    return ModelSchema(kind=kind, fields=fields)


def _model_kind(node: ast.ClassDef) -> ModelKind | None:
    if any(_is_base_model(base) for base in node.bases):
        return ModelKind.PYDANTIC
    if any(_is_dataclass_decorator(decorator) for decorator in node.decorator_list):
        return ModelKind.DATACLASS
    return None


def _is_base_model(base: ast.expr) -> bool:
    text = ast.unparse(base)
    return text == "BaseModel" or text.endswith(".BaseModel")


def _is_dataclass_decorator(decorator: ast.expr) -> bool:
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    return ast.unparse(target) in ("dataclass", "dataclasses.dataclass")


def _is_model_field(statement: ast.stmt) -> bool:
    if not isinstance(statement, ast.AnnAssign) or not isinstance(statement.target, ast.Name):
        return False
    name = statement.target.id
    if name.startswith("_") or name == "model_config":
        return False
    return ast.unparse(statement.annotation).split("[", 1)[0] not in ("ClassVar", "typing.ClassVar")


def _model_field(statement: ast.AnnAssign) -> ModelField:
    assert isinstance(statement.target, ast.Name)
    name = statement.target.id
    annotation = canonical_annotation(statement.annotation)
    value = statement.value
    if value is None:
        return ModelField(name=name, annotation=annotation, required=True)
    if isinstance(value, ast.Call) and ast.unparse(value.func) in _FIELD_FUNCTIONS:
        return _field_call(name, annotation, value)
    return ModelField(name=name, annotation=annotation, required=False, default=canonical_default(value))


def _field_call(name: str, annotation: str, call: ast.Call) -> ModelField:
    """Read `Field(...)` or `field(...)` the way the design table says: no default means required."""
    keywords = {keyword.arg: keyword.value for keyword in call.keywords if keyword.arg is not None}
    factory = keywords.get("default_factory")
    if factory is not None:
        return ModelField(name=name, annotation=annotation, required=False, default_factory=canonical_default(factory))
    value = keywords.get("default", call.args[0] if call.args else None)
    if value is None or (isinstance(value, ast.Constant) and value.value is Ellipsis):
        return ModelField(name=name, annotation=annotation, required=True)
    return ModelField(name=name, annotation=annotation, required=False, default=canonical_default(value))


def _parameter(argument: ast.arg, kind: ParameterKind, default: ast.expr | None) -> Parameter:
    return Parameter(
        name=argument.arg,
        kind=kind,
        annotation=_annotation(argument.annotation),
        default=None if default is None else canonical_default(default),
    )


def _annotation(node: ast.expr | None) -> str | None:
    return None if node is None else canonical_annotation(node)

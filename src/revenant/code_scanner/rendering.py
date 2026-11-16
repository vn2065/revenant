"""Render extracted shapes back to Python source (Requirements 16.1 and 16.2).

A signature renders as `def name(params) -> ret:` on one line. When that line would be longer
than 88 characters, it renders one parameter per line with a trailing comma. The `/` and `*`
markers appear where the parameter kinds require them, and `async` appears when the shape is
async. A class renders its header, its fields and its method signatures. Extracting from the
rendered source gives back an equal shape, which the property tests check.
"""

from revenant.models import ClassShape, FunctionSignature, ModelField, ModelKind, Parameter, ParameterKind
from revenant.runtime import implements

MAX_LINE_LENGTH = 88
INDENT = "    "


@implements("drift-detector-core/REQ-16.1")
def render_signature(signature: FunctionSignature, indent: str = "") -> str:
    """Return the source of a function signature, without a body, with its first line at `indent`."""
    prefix = "async " if signature.is_async else ""
    head = f"{indent}{prefix}def {signature.name}("
    tail = f"){_return_text(signature.return_annotation)}:"
    parameters = _parameter_texts(signature.parameters)
    flat = f"{head}{', '.join(parameters)}{tail}"
    if len(flat) <= MAX_LINE_LENGTH:
        return flat
    lines = [head] + [f"{indent}{INDENT}{text}," for text in parameters] + [f"{indent}{tail}"]
    return "\n".join(lines)


@implements("drift-detector-core/REQ-16.1")
def render_class(shape: ClassShape, indent: str = "") -> str:
    """Return the source of a class: its header, its model fields and its method signatures."""
    model = shape.data_model
    header: list[str] = []
    bases = ""
    if model is not None and model.kind is ModelKind.DATACLASS:
        header.append(f"{indent}@dataclass")
    if model is not None and model.kind is ModelKind.PYDANTIC:
        bases = "(BaseModel)"
    header.append(f"{indent}class {shape.name}{bases}:")
    body = indent + INDENT
    members: list[str] = []
    if model is not None:
        members += [f"{body}{render_field(field, model.kind)}" for field in model.fields]
    for method in shape.methods:
        members.append(render_signature(method, body))
        members.append(f"{body}{INDENT}...")
    if not members:
        members.append(f"{body}pass")
    return "\n".join(header + members)


def _return_text(annotation: str | None) -> str:
    return "" if annotation is None else f" -> {annotation}"


def _parameter_texts(parameters: tuple[Parameter, ...]) -> list[str]:
    """Return each parameter's text, with a bare `*` before keyword-only parameters that have no `*args`, and `/` after the positional-only ones."""
    has_var_positional = any(parameter.kind is ParameterKind.VAR_POSITIONAL for parameter in parameters)
    last_positional_only = max(
        (index for index, parameter in enumerate(parameters) if parameter.kind is ParameterKind.POSITIONAL_ONLY),
        default=None,
    )
    texts: list[str] = []
    bare_star_written = False
    for index, parameter in enumerate(parameters):
        if parameter.kind is ParameterKind.KEYWORD_ONLY and not has_var_positional and not bare_star_written:
            texts.append("*")
            bare_star_written = True
        texts.append(_parameter_text(parameter))
        if index == last_positional_only:
            texts.append("/")
    return texts


def _parameter_text(parameter: Parameter) -> str:
    prefix = {ParameterKind.VAR_POSITIONAL: "*", ParameterKind.VAR_KEYWORD: "**"}.get(parameter.kind, "")
    text = f"{prefix}{parameter.name}"
    if parameter.annotation is not None:
        text += f": {parameter.annotation}"
        return text if parameter.default is None else f"{text} = {parameter.default}"
    return text if parameter.default is None else f"{text}={parameter.default}"


def render_field(field: ModelField, kind: ModelKind) -> str:
    """Return one field line, without indentation. A factory is written as `Field(...)` for Pydantic and `field(...)` for dataclasses."""
    if field.annotation is None:
        raise ValueError(f"field {field.name!r} has no annotation and cannot be rendered")
    text = f"{field.name}: {field.annotation}"
    if field.required:
        return text
    if field.default is not None:
        return f"{text} = {field.default}"
    if field.default_factory is not None:
        constructor = "Field" if kind is ModelKind.PYDANTIC else "field"
        return f"{text} = {constructor}(default_factory={field.default_factory})"
    raise ValueError(f"field {field.name!r} is optional but has no default and cannot be rendered")

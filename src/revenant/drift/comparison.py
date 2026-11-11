"""Compare a declared shape with the code that implements it (Requirements 6.1, 6.3, 6.4, 7.3 to 7.5).

Signatures compare position by position. At each position the parameter may be missing or
extra, or differ in name, kind, annotation, or default. Annotations and defaults are already
canonical text (see `code_scanner/annotations.py`), so formatting and equivalent spellings
do not differ here. The function name and return annotation are compared too. Bodies,
docstrings, decorators and `async` are not compared.

Models compare their fields by name, so field order does not matter. A field differs when it
is missing or extra, when its annotation differs, when its required status differs, or, for
two optional fields, when its default or default factory differs. Only the fields written in
each class body are compared. The model kind (Pydantic or dataclass) is not compared in v1.
Two plain classes differ only by name.
"""

from revenant.models import (
    ClassShape,
    Difference,
    DifferenceKind,
    FunctionSignature,
    ModelField,
    Parameter,
    ParameterKind,
)
from revenant.runtime import implements


@implements("drift-detector-core/REQ-6.1", "drift-detector-core/REQ-6.3", "drift-detector-core/REQ-6.4")
def compare_signatures(spec_side: FunctionSignature, code_side: FunctionSignature) -> list[Difference]:
    """Return every difference between a declared signature and a code signature, in a fixed order."""
    differences: list[Difference] = []
    if spec_side.name != code_side.name:
        differences.append(Difference(kind=DifferenceKind.NAME, subject=spec_side.name, spec_value=spec_side.name, code_value=code_side.name))
    spec_parameters, code_parameters = spec_side.parameters, code_side.parameters
    for position in range(max(len(spec_parameters), len(code_parameters))):
        if position >= len(code_parameters):
            parameter = spec_parameters[position]
            differences.append(
                Difference(kind=DifferenceKind.PARAMETER_MISSING_IN_CODE, subject=parameter.name, spec_value=describe_parameter(parameter))
            )
        elif position >= len(spec_parameters):
            parameter = code_parameters[position]
            differences.append(
                Difference(kind=DifferenceKind.PARAMETER_EXTRA_IN_CODE, subject=parameter.name, code_value=describe_parameter(parameter))
            )
        else:
            differences.extend(_parameter_differences(spec_parameters[position], code_parameters[position]))
    if spec_side.return_annotation != code_side.return_annotation:
        differences.append(
            Difference(
                kind=DifferenceKind.RETURN_ANNOTATION,
                subject="return",
                spec_value=spec_side.return_annotation,
                code_value=code_side.return_annotation,
            )
        )
    return differences


@implements("drift-detector-core/REQ-6.1", "drift-detector-core/REQ-6.4")
def compare_shapes(spec_side: FunctionSignature | ClassShape, code_side: FunctionSignature | ClassShape) -> list[Difference]:
    """Compare two shapes of the same kind: signatures, or classes by name and then by fields.

    Raises:
        TypeError: if one shape is a function and the other a class. Pairing never produces
            such a pair, so this signals a bug.
    """
    if isinstance(spec_side, FunctionSignature) and isinstance(code_side, FunctionSignature):
        return compare_signatures(spec_side, code_side)
    if isinstance(spec_side, ClassShape) and isinstance(code_side, ClassShape):
        differences: list[Difference] = []
        if spec_side.name != code_side.name:
            differences.append(Difference(kind=DifferenceKind.NAME, subject=spec_side.name, spec_value=spec_side.name, code_value=code_side.name))
        return differences + compare_models(spec_side, code_side)
    raise TypeError("a function cannot be compared with a class")


@implements("drift-detector-core/REQ-7.3", "drift-detector-core/REQ-7.4", "drift-detector-core/REQ-7.5")
def compare_models(spec_side: ClassShape, code_side: ClassShape) -> list[Difference]:
    """Return the field differences between a declared class and a code class, in declaration order.

    A class with no model data counts as having no fields, so every declared field is then
    missing from the code.
    """
    spec_fields = spec_side.data_model.fields if spec_side.data_model is not None else ()
    code_fields = code_side.data_model.fields if code_side.data_model is not None else ()
    code_by_name = {field.name: field for field in code_fields}
    spec_names = {field.name for field in spec_fields}
    differences: list[Difference] = []
    for spec_field in spec_fields:
        code_field = code_by_name.get(spec_field.name)
        if code_field is None:
            differences.append(Difference(kind=DifferenceKind.FIELD_MISSING_IN_CODE, subject=spec_field.name, spec_value=describe_field(spec_field)))
        else:
            differences.extend(_field_differences(spec_field, code_field))
    for code_field in code_fields:
        if code_field.name not in spec_names:
            differences.append(Difference(kind=DifferenceKind.FIELD_EXTRA_IN_CODE, subject=code_field.name, code_value=describe_field(code_field)))
    return differences


def describe_parameter(parameter: Parameter) -> str:
    """Return a short text for a parameter, such as `count: int = 1` or `*args`."""
    prefix = {ParameterKind.VAR_POSITIONAL: "*", ParameterKind.VAR_KEYWORD: "**"}.get(parameter.kind, "")
    text = prefix + parameter.name
    if parameter.annotation is not None:
        text += f": {parameter.annotation}"
    if parameter.default is not None:
        text += f" = {parameter.default}"
    return text


def describe_field(field: ModelField) -> str:
    """Return a short text for a model field, such as `count: int = 1` or `tags: list[str] = default_factory(list)`."""
    text = field.name
    if field.annotation is not None:
        text += f": {field.annotation}"
    if field.default is not None:
        text += f" = {field.default}"
    elif field.default_factory is not None:
        text += f" = default_factory({field.default_factory})"
    if field.required:
        text += " (required)"
    return text


def _parameter_differences(spec_side: Parameter, code_side: Parameter) -> list[Difference]:
    """Compare one position attribute by attribute, so each changed attribute is reported."""
    subject = spec_side.name
    differences: list[Difference] = []
    if spec_side.name != code_side.name:
        differences.append(Difference(kind=DifferenceKind.PARAMETER_NAME, subject=subject, spec_value=spec_side.name, code_value=code_side.name))
    if spec_side.kind != code_side.kind:
        differences.append(
            Difference(kind=DifferenceKind.PARAMETER_KIND, subject=subject, spec_value=spec_side.kind.value, code_value=code_side.kind.value)
        )
    if spec_side.annotation != code_side.annotation:
        differences.append(
            Difference(
                kind=DifferenceKind.PARAMETER_ANNOTATION,
                subject=subject,
                spec_value=spec_side.annotation,
                code_value=code_side.annotation,
            )
        )
    if (spec_side.default is None) != (code_side.default is None):
        differences.append(
            Difference(kind=DifferenceKind.PARAMETER_OPTIONALITY, subject=subject, spec_value=spec_side.default, code_value=code_side.default)
        )
    elif spec_side.default is not None and spec_side.default != code_side.default:
        differences.append(
            Difference(kind=DifferenceKind.PARAMETER_DEFAULT, subject=subject, spec_value=spec_side.default, code_value=code_side.default)
        )
    return differences


def _field_differences(spec_side: ModelField, code_side: ModelField) -> list[Difference]:
    """Compare one field: annotation, then required status, then (for optional fields) default or factory."""
    subject = spec_side.name
    differences: list[Difference] = []
    if spec_side.annotation != code_side.annotation:
        differences.append(
            Difference(kind=DifferenceKind.FIELD_ANNOTATION, subject=subject, spec_value=spec_side.annotation, code_value=code_side.annotation)
        )
    if spec_side.required != code_side.required:
        differences.append(
            Difference(
                kind=DifferenceKind.FIELD_OPTIONALITY,
                subject=subject,
                spec_value="required" if spec_side.required else "optional",
                code_value="required" if code_side.required else "optional",
            )
        )
    elif not spec_side.required:
        if spec_side.default_factory != code_side.default_factory:
            differences.append(
                Difference(
                    kind=DifferenceKind.FIELD_DEFAULT_FACTORY,
                    subject=subject,
                    spec_value=spec_side.default_factory,
                    code_value=code_side.default_factory,
                )
            )
        elif spec_side.default != code_side.default:
            differences.append(Difference(kind=DifferenceKind.FIELD_DEFAULT, subject=subject, spec_value=spec_side.default, code_value=code_side.default))
    return differences

"""Compare a declared shape with the code that implements it (Requirements 6.1, 6.3 and 6.4).

Signatures compare position by position. At each position the parameter may be missing or
extra, or differ in name, kind, annotation, or default. Annotations and defaults are already
canonical text (see `code_scanner/annotations.py`), so formatting and equivalent spellings
do not differ here. The function name and return annotation are compared too. Bodies,
docstrings, decorators and `async` are not compared.

Model comparison (fields) is task 3.2. Until then two classes differ only if their names do.
"""

from revenant.models import ClassShape, Difference, DifferenceKind, FunctionSignature, Parameter, ParameterKind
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
    """Compare two shapes of the same kind. Classes differ only by name until task 3.2.

    Raises:
        TypeError: if one shape is a function and the other a class. Pairing never produces
            such a pair, so this signals a bug.
    """
    if isinstance(spec_side, FunctionSignature) and isinstance(code_side, FunctionSignature):
        return compare_signatures(spec_side, code_side)
    if isinstance(spec_side, ClassShape) and isinstance(code_side, ClassShape):
        if spec_side.name == code_side.name:
            return []
        return [Difference(kind=DifferenceKind.NAME, subject=spec_side.name, spec_value=spec_side.name, code_value=code_side.name)]
    raise TypeError("a function cannot be compared with a class")


def describe_parameter(parameter: Parameter) -> str:
    """Return a short text for a parameter, such as `count: int = 1` or `*args`."""
    prefix = {ParameterKind.VAR_POSITIONAL: "*", ParameterKind.VAR_KEYWORD: "**"}.get(parameter.kind, "")
    text = prefix + parameter.name
    if parameter.annotation is not None:
        text += f": {parameter.annotation}"
    if parameter.default is not None:
        text += f" = {parameter.default}"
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

"""Name the kind of a finding from its shape (drift-detector-core Requirement 20).

The kind comes from the shape and the qualified name only. It never comes from the case of a name,
so `Candy` in a module is not taken for a model.
"""

from revenant.models import ClassShape, FindingKind, FunctionSignature
from revenant.runtime import implements


@implements("drift-detector-core/REQ-20.2")
def shape_kind(qualified_name: str, shape: FunctionSignature | ClassShape) -> FindingKind:
    """Return the kind of a declaration or element from its shape and its name.

    A function is `function`, or `method` when its qualified name holds a dot. A class with a data
    model is `model`, and any other class is `class`.
    """
    if isinstance(shape, FunctionSignature):
        return FindingKind.METHOD if "." in qualified_name else FindingKind.FUNCTION
    return FindingKind.MODEL if shape.data_model is not None else FindingKind.CLASS

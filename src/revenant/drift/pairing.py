"""Pair interface declarations with code elements (Requirements 5.1 to 5.5).

Only top-level elements (no dot in the qualified name) pair with top-level declarations.
Methods pair through their class: a declared method `Class.method` pairs with the method
element of the class that the declaration's class paired with, when that class has such a
method. Pairing runs on one spec. An element reference belongs to the spec when it names
that spec, or when it is plain and the spec defines its ID. The engine reports ambiguous
plain references before pairing, so this rule never has to choose between specs.
"""

from revenant.drift.linking import candidate_specs, covers, requirement_sort_key, spec_index
from revenant.models import ClassShape, CodeElement, InterfaceDeclaration, Pairing, Spec
from revenant.runtime import implements


@implements("drift-detector-core/REQ-5.1", "drift-detector-core/REQ-5.2", "drift-detector-core/REQ-5.3", "drift-detector-core/REQ-5.4", "drift-detector-core/REQ-5.5")
def pair_declarations(spec: Spec, elements: list[CodeElement]) -> list[Pairing]:
    """Return one pairing per declaration of `spec`, in declaration order.

    `element` is None when nothing pairs with the declaration. Declarations keep their order;
    the inputs' order does not change the result.
    """
    index = spec_index([spec])
    declarations = list(spec.interfaces)
    top_level = sorted((i for i, d in enumerate(declarations) if "." not in d.qualified_name), key=lambda i: _declaration_key(declarations[i]))
    top_elements = sorted((e for e in elements if "." not in e.qualified_name), key=_element_key)

    candidates = {
        i: [j for j, element in enumerate(top_elements) if _same_kind(declarations[i], element) and _covers_declaration(element, declarations[i], spec, index)]
        for i in top_level
    }
    paired: dict[int, int] = {}
    used: set[int] = set()

    for i in top_level:
        for j in candidates[i]:
            if j not in used and top_elements[j].qualified_name == declarations[i].qualified_name:
                paired[i] = j
                used.add(j)
                break

    for i in top_level:
        if i in paired:
            continue
        open_candidates = [j for j in candidates[i] if j not in used]
        if len(open_candidates) != 1:
            continue
        j = open_candidates[0]
        competitors = [k for k in top_level if k not in paired and j in candidates[k]]
        if competitors == [i]:
            paired[i] = j
            used.add(j)

    results: dict[int, Pairing] = {}
    for i, declaration in enumerate(declarations):
        element = top_elements[paired[i]] if i in paired else None
        results[i] = Pairing(declaration=declaration, element=element)

    names = {declaration.qualified_name: i for i, declaration in enumerate(declarations)}
    for i, declaration in enumerate(declarations):
        class_name, separator, method_name = declaration.qualified_name.rpartition(".")
        if not separator:
            continue
        class_index = names.get(class_name)
        if class_index is None or class_index not in paired:
            continue
        class_element = top_elements[paired[class_index]]
        results[i] = Pairing(declaration=declaration, element=_method_element(class_element, method_name, elements))

    return [results[i] for i in range(len(declarations))]


def _covers_declaration(element: CodeElement, declaration: InterfaceDeclaration, spec: Spec, index: dict[str, frozenset[str]]) -> bool:
    """True when a reference of `element` belongs to `spec` and covers one of the declaration's IDs."""
    for reference in element.references:
        if candidate_specs(reference, index) != (spec.name,):
            continue
        if any(covers(reference.requirement_id, requirement_id) for requirement_id in declaration.requirement_ids):
            return True
    return False


def _same_kind(declaration: InterfaceDeclaration, element: CodeElement) -> bool:
    return isinstance(declaration.shape, ClassShape) == isinstance(element.shape, ClassShape)


def _method_element(class_element: CodeElement, method_name: str, elements: list[CodeElement]) -> CodeElement | None:
    """Return the element of `method_name` inside the paired class, or None if the class lacks it.

    Method elements follow their class in the file, so the first element with the method's
    qualified name below the class line is the method of this class, even when another class
    of the same name appears later in the file.
    """
    if not isinstance(class_element.shape, ClassShape) or not any(method.name == method_name for method in class_element.shape.methods):
        return None
    qualified_name = f"{class_element.qualified_name}.{method_name}"
    matches = [
        element
        for element in elements
        if element.file == class_element.file and element.qualified_name == qualified_name and element.location.line > class_element.location.line
    ]
    return min(matches, key=lambda element: element.location.line, default=None)


def _declaration_key(declaration: InterfaceDeclaration) -> tuple[tuple[int, ...], str, str, int]:
    first = min(requirement_sort_key(requirement_id) for requirement_id in declaration.requirement_ids)
    return (first, declaration.qualified_name, declaration.spec, declaration.location.line)


def _element_key(element: CodeElement) -> tuple[tuple[int, ...], str, str, int]:
    first = min((requirement_sort_key(reference.requirement_id) for reference in element.references), default=(10**9,))
    return (first, element.qualified_name, element.file, element.location.line)

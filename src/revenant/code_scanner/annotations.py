"""Canonical text for annotations and defaults (Requirements 6.2 and 7.4).

Two annotations or defaults are equal when their canonical texts are equal. Printing with
`ast.unparse` removes formatting differences: spacing, quote style, redundant parentheses
and numeric spellings such as `1_000`. For annotations, a small fixed set of equivalent
typing spellings is rewritten first:

- `Optional[X]` becomes `X | None`.
- `Union[A, B, ...]` becomes `A | B | ...`, keeping member order; `Union[A]` becomes `A`.
- Unions are flattened into one left-to-right chain, so `A | (B | C)` is `A | B | C`.
- `typing.Name` becomes `Name`.
- `List`, `Dict`, `Set`, `FrozenSet`, `Tuple`, `Type` become their builtin forms.

Nothing else is treated as equal: member order matters, duplicates are kept, and a quoted
forward reference such as `"Candy"` is not the same as `Candy`.
"""

import ast
import copy

from revenant.runtime import implements

_BUILTIN_FORMS = {"List": "list", "Dict": "dict", "Set": "set", "FrozenSet": "frozenset", "Tuple": "tuple", "Type": "type"}


@implements("drift-detector-core/REQ-6.2", "drift-detector-core/REQ-7.4")
def canonical_annotation(node: ast.expr) -> str:
    """Return the canonical text of an annotation. The node itself is not changed."""
    return ast.unparse(_Canonicaliser().visit(copy.deepcopy(node)))


@implements("drift-detector-core/REQ-6.2", "drift-detector-core/REQ-7.4")
def canonical_default(node: ast.expr) -> str:
    """Return the canonical text of a default value: its `ast.unparse` form."""
    return ast.unparse(node)


class _Canonicaliser(ast.NodeTransformer):
    """Rewrites from the leaves up, so each node sees already-canonical children."""

    def visit_Name(self, node: ast.Name) -> ast.Name:
        return ast.Name(id=_BUILTIN_FORMS.get(node.id, node.id), ctx=ast.Load())

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.value, ast.Name) and node.value.id == "typing":
            return self.visit_Name(ast.Name(id=node.attr, ctx=ast.Load()))
        return node

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        base = node.value
        if not isinstance(base, ast.Name):
            return node
        if base.id == "Optional" and not isinstance(node.slice, ast.Tuple):
            return _union([node.slice, ast.Constant(value=None)])
        if base.id == "Union":
            members = node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]
            if members:
                return _union(members)
        return node

    def visit_BinOp(self, node: ast.BinOp) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.op, ast.BitOr):
            return _union([node])
        return node


def _union(members: list[ast.expr]) -> ast.expr:
    """Build one left-to-right `|` chain from the members, flattening nested unions."""
    flat = [leaf for member in members for leaf in _union_members(member)]
    chain = flat[0]
    for member in flat[1:]:
        chain = ast.BinOp(left=chain, op=ast.BitOr(), right=member)
    return chain


def _union_members(node: ast.expr) -> list[ast.expr]:
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return [*_union_members(node.left), *_union_members(node.right)]
    return [node]

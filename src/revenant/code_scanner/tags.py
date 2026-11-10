"""Read `@implements` tags from decorators (Requirements 3.5 and 3.12).

A decorator is a Revenant tag only when it names `revenant.runtime.implements`, as the
file's own imports show:

- `from revenant.runtime import implements [as name]`, or `import *` from that module,
  makes the bare name a tag.
- `import revenant.runtime [as name]` and `from revenant import runtime [as name]` make
  `<name>.implements` a tag. Without an alias the name is the dotted `revenant.runtime`.

Other forms are not tags: relative imports, another package's `implements`, a local
function of the same name, and `import revenant` followed by `revenant.runtime.implements`
(that import does not bind the submodule). Imports are read from the whole module,
including imports inside functions and `try` blocks.

Each argument must be a string literal matching `QUALIFIED_ID_PATTERN`, the pattern that
`implements` checks at run time, so the scanner and the runtime accept the same IDs.
Comment tags (`# spec:`) are read in task 3.5.
"""

import ast
from dataclasses import dataclass

from revenant.models import ErrorKind, Location, ScanError, SpecReference
from revenant.runtime import QUALIFIED_ID_PATTERN, implements

RUNTIME_MODULE = "revenant.runtime"
PACKAGE = "revenant"
TAG_NAME = "implements"
EXAMPLE = 'for example `@implements("REQ-1.2")`'


@dataclass(frozen=True)
class ImplementsImports:
    """The names through which a module can reach `implements`.

    `function_names` are bound to the function itself. `module_names` are dotted names bound
    to the runtime module, so `<module name>.implements(...)` is a tag.
    """

    function_names: frozenset[str] = frozenset()
    module_names: frozenset[str] = frozenset()


@dataclass(frozen=True)
class DecoratorTags:
    """The tags on one definition.

    `tagged` is true when a decorator names `implements`, even if its arguments are invalid.
    `references` are the valid references, without duplicates, in source order. `errors`
    describe each invalid argument or misuse at its own line.
    """

    tagged: bool = False
    references: tuple[SpecReference, ...] = ()
    errors: tuple[ScanError, ...] = ()


@implements("drift-detector-core/REQ-3.5")
def read_implements_imports(module: ast.Module) -> ImplementsImports:
    """Collect the names that the module's imports bind to `implements` and to the runtime module."""
    function_names: set[str] = set()
    module_names: set[str] = set()
    for node in ast.walk(module):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            if node.module == RUNTIME_MODULE:
                for alias in node.names:
                    if alias.name == "*":
                        function_names.add(TAG_NAME)
                    elif alias.name == TAG_NAME:
                        function_names.add(alias.asname or alias.name)
            elif node.module == PACKAGE:
                for alias in node.names:
                    if alias.name == "runtime":
                        module_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == RUNTIME_MODULE:
                    module_names.add(alias.asname or alias.name)
    return ImplementsImports(function_names=frozenset(function_names), module_names=frozenset(module_names))


@implements("drift-detector-core/REQ-3.5", "drift-detector-core/REQ-3.12")
def read_implements_tags(decorators: list[ast.expr], imports: ImplementsImports, file: str) -> DecoratorTags:
    """Read the `implements` tags among one definition's decorators.

    A bare `@implements`, a call without IDs, keyword arguments, non-literal arguments and
    malformed IDs are `tag` errors at the line of the offending node.
    """
    tagged = False
    references: list[SpecReference] = []
    errors: list[ScanError] = []
    seen: set[tuple[str | None, str]] = set()
    for decorator in decorators:
        call = decorator if isinstance(decorator, ast.Call) else None
        target = decorator if call is None else call.func
        if not _refers_to_implements(target, imports):
            continue
        tagged = True
        if call is None:
            errors.append(_tag_error(file, decorator.lineno, f"@implements must be called with one or more requirement IDs, {EXAMPLE}."))
            continue
        if not call.args and not call.keywords:
            errors.append(_tag_error(file, decorator.lineno, f"@implements needs at least one requirement ID, {EXAMPLE}."))
        for keyword in call.keywords:
            errors.append(_tag_error(file, keyword.lineno, "@implements takes requirement IDs as positional string arguments, not keyword arguments."))
        for argument in call.args:
            if not (isinstance(argument, ast.Constant) and isinstance(argument.value, str)):
                errors.append(
                    _tag_error(
                        file,
                        argument.lineno,
                        f'@implements arguments must be string literals such as "REQ-1.2", but this one is `{ast.unparse(argument)}`.',
                    )
                )
                continue
            text = argument.value
            if QUALIFIED_ID_PATTERN.fullmatch(text) is None:
                errors.append(
                    _tag_error(
                        file,
                        argument.lineno,
                        f"{text!r} is not a valid requirement ID. Expected REQ-<number>[.<number>...], optionally prefixed by a spec name and '/', "
                        "for example 'candy-ledger/REQ-1.2'.",
                    )
                )
                continue
            spec, _, requirement_id = text.rpartition("/")
            key = (spec or None, requirement_id)
            if key not in seen:
                seen.add(key)
                references.append(SpecReference(spec=spec or None, requirement_id=requirement_id, location=Location(file=file, line=argument.lineno)))
    return DecoratorTags(tagged=tagged, references=tuple(references), errors=tuple(errors))


def _refers_to_implements(node: ast.expr, imports: ImplementsImports) -> bool:
    if isinstance(node, ast.Name):
        return node.id in imports.function_names
    if isinstance(node, ast.Attribute) and node.attr == TAG_NAME:
        module_name = _dotted_name(node.value)
        return module_name is not None and module_name in imports.module_names
    return False


def _dotted_name(node: ast.expr) -> str | None:
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return ".".join(reversed(parts))


def _tag_error(file: str, line: int, message: str) -> ScanError:
    return ScanError(kind=ErrorKind.TAG, message=message, location=Location(file=file, line=line))

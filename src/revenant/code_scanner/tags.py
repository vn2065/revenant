"""Read `@implements` tags from decorators and `# spec:` tags from comments (Requirements 3.5 to 3.8 and 3.12 to 3.14).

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

A comment is a tag when it reads `# spec:` and names a `REQ-` ID, and it sits in one of two
places. Above a definition, it stands alone on its line, directly above the `def` or `class`
line or directly above the definition's first decorator, and only decorator lines may come
between it and the definition. At the end of a `def` or `class` line, including the first line
of a multi-line signature, it is a tag of that definition (3.13). A comment at the end of any
other code line is not a tag, and the scanner warns about it (3.14). Its IDs are split on commas
and checked like decorator arguments. A definition's tags come from its decorators, from its
comment above and from its trailing comment together.
"""

import ast
import io
import re
import tokenize
from dataclasses import dataclass

from revenant.models import ContractKind, ContractTag, ErrorKind, Location, ScanError, SpecReference
from revenant.runtime import QUALIFIED_ID_PATTERN, implements

RUNTIME_MODULE = "revenant.runtime"
PACKAGE = "revenant"
TAG_NAME = "implements"
CONTRACT_NAMES = {"requires": ContractKind.REQUIRES, "ensures": ContractKind.ENSURES}
EXAMPLE = 'for example `@implements("REQ-1.2")`'
SPEC_COMMENT = re.compile(r"#\s*spec:\s*(.*)", re.ASCII)
EXPECTED_ID = "Expected REQ-<number>[.<number>...], optionally prefixed by a spec name and '/', for example 'candy-ledger/REQ-1.2'."


@dataclass(frozen=True)
class ImplementsImports:
    """The names through which a module can reach `implements`.

    `function_names` are bound to the function itself. `module_names` are dotted names bound
    to the runtime module, so `<module name>.implements(...)` is a tag.
    """

    function_names: frozenset[str] = frozenset()
    module_names: frozenset[str] = frozenset()
    contract_names: tuple[tuple[str, ContractKind], ...] = ()


@dataclass(frozen=True)
class DefinitionTags:
    """The tags on one definition, from its decorators and from the `# spec:` comment above it.

    `tagged` is true when a decorator names `implements` or a comment is attached, even if
    its arguments are invalid. `references` are the valid references, without duplicates,
    in source order. `errors` describe each invalid argument or misuse at its own line.
    """

    tagged: bool = False
    references: tuple[SpecReference, ...] = ()
    errors: tuple[ScanError, ...] = ()
    contracts: tuple[ContractTag, ...] = ()


@dataclass(frozen=True)
class CommentTag:
    """The tags in one `# spec:` comment. Its references and errors all sit on the comment's line.

    `trailing` is true when code comes before the comment on its line. Only a trailing comment on a
    `def` or `class` line is a tag (3.13). The scanner reads the flag to tell the two apart.
    """

    references: tuple[SpecReference, ...] = ()
    errors: tuple[ScanError, ...] = ()
    trailing: bool = False


@implements("drift-detector-core/REQ-3.5")
def read_implements_imports(module: ast.Module) -> ImplementsImports:
    """Collect the names that the module's imports bind to `implements` and to the runtime module."""
    function_names: set[str] = set()
    module_names: set[str] = set()
    contract_names: dict[str, ContractKind] = {}
    for node in ast.walk(module):
        if isinstance(node, ast.ImportFrom) and node.level == 0:
            if node.module == RUNTIME_MODULE:
                for alias in node.names:
                    if alias.name == "*":
                        function_names.add(TAG_NAME)
                        contract_names.update(CONTRACT_NAMES)
                    elif alias.name == TAG_NAME:
                        function_names.add(alias.asname or alias.name)
                    elif alias.name in CONTRACT_NAMES:
                        contract_names[alias.asname or alias.name] = CONTRACT_NAMES[alias.name]
            elif node.module == PACKAGE:
                for alias in node.names:
                    if alias.name == "runtime":
                        module_names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == RUNTIME_MODULE:
                    module_names.add(alias.asname or alias.name)
    return ImplementsImports(
        function_names=frozenset(function_names),
        module_names=frozenset(module_names),
        contract_names=tuple(sorted(contract_names.items())),
    )


@implements("drift-detector-core/REQ-3.5", "drift-detector-core/REQ-3.12")
def read_implements_tags(decorators: list[ast.expr], imports: ImplementsImports, file: str) -> DefinitionTags:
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
            reference = _valid_reference(argument.value, file, argument.lineno)
            if reference is None:
                errors.append(_invalid_id_error(argument.value, file, argument.lineno))
                continue
            key = (reference.spec, reference.requirement_id)
            if key not in seen:
                seen.add(key)
                references.append(reference)
    return DefinitionTags(tagged=tagged, references=tuple(references), errors=tuple(errors))


@implements("drift-detector-core/REQ-3.6", "drift-detector-core/REQ-3.12", "drift-detector-core/REQ-3.13", "drift-detector-core/REQ-3.14")
def read_comment_tags(text: str, file: str) -> dict[int, CommentTag]:
    """Return the `# spec:` comments that name a `REQ-` ID, keyed by line.

    A comment that stands alone on its line is a candidate tag (3.6). A comment at the end of a code
    line is returned too, with `trailing` set, so that `definition_tags` can take the one on a `def` or
    `class` line (3.13), and the scanner can warn about the others (3.14). The column is measured in
    the physical line of the text, not in `token.line`. Each comma-separated ID is checked like a
    decorator argument, so a malformed one is a `tag` error at the comment's line when the comment is
    a tag (3.12).
    """
    lines = text.split("\n")
    comments: dict[int, CommentTag] = {}
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type != tokenize.COMMENT:
            continue
        match = SPEC_COMMENT.fullmatch(token.string)
        if match is None or "REQ-" not in match.group(1):
            continue
        line = token.start[0]
        trailing = bool(lines[line - 1][: token.start[1]].strip())
        comments[line] = _comment_tag(match.group(1), file, line, trailing)
    return comments


@implements("drift-detector-core/REQ-3.6", "drift-detector-core/REQ-3.7")
def attached_comment_tag(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, comments: dict[int, CommentTag]) -> CommentTag | None:
    """Return the `# spec:` comment that the definition carries, or None when it carries none.

    The comment must sit directly above the `def` or `class` line, or directly above the first
    decorator. Only decorator lines may come between it and the definition, so a blank line,
    another comment or code breaks the link (3.7).
    """
    line = attached_comment_line(node, comments)
    return None if line is None else comments[line]


def attached_comment_line(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, comments: dict[int, CommentTag]) -> int | None:
    """Return the line of the `# spec:` comment that the definition carries, or None when it carries none.

    A trailing comment never attaches to the definition below it (3.6). Its only place as a tag is
    the end of its own `def` or `class` line (3.13), which `definition_tags` reads.
    """
    decorator_lines: set[int] = set()
    for decorator in node.decorator_list:
        decorator_lines.update(range(decorator.lineno, decorator.end_lineno + 1))
    first_line = min(decorator_lines, default=node.lineno)
    line = node.lineno - 1
    while line in decorator_lines:
        line -= 1
    if line not in (node.lineno - 1, first_line - 1) or line not in comments or comments[line].trailing:
        return None
    return line


@implements("drift-detector-core/REQ-3.8", "drift-detector-core/REQ-3.13")
def definition_tags(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    imports: ImplementsImports,
    comments: dict[int, CommentTag],
    file: str,
) -> DefinitionTags:
    """Return the tags of one definition, read from its decorators, its attached comment and its trailing comment.

    The trailing comment counts only when it sits on the definition's `def` or `class` line (3.13).
    Repeated references are kept once, at their first occurrence in source order.
    """
    decorator_tags = read_implements_tags(node.decorator_list, imports, file)
    contract_tags = read_contract_tags(node.decorator_list, imports, file)
    sources = [tags for tags in (attached_comment_tag(node, comments), _trailing_def_tag(node, comments)) if tags is not None]
    if not sources and not contract_tags.tagged:
        return decorator_tags
    references = sorted(
        (
            *decorator_tags.references,
            *(contract.reference for contract in contract_tags.contracts),
            *(reference for source in sources for reference in source.references),
        ),
        key=lambda reference: reference.location.line,
    )
    errors = (*decorator_tags.errors, *contract_tags.errors, *(error for source in sources for error in source.errors))
    return DefinitionTags(tagged=True, references=_unique(references), errors=errors, contracts=contract_tags.contracts)


@implements("contracts/REQ-6.1", "contracts/REQ-6.2", "contracts/REQ-6.3")
def read_contract_tags(decorators: list[ast.expr], imports: ImplementsImports, file: str) -> DefinitionTags:
    """Read the `requires` and `ensures` contracts among one definition's decorators.

    The first positional argument is the requirement ID, a string literal like an `implements` argument; the predicate
    after it is not read. A contract counts as a tag, so its ID traces its requirement and an unknown ID is a GHOST.
    """
    names = dict(imports.contract_names)
    contracts: list[ContractTag] = []
    errors: list[ScanError] = []
    for decorator in decorators:
        call = decorator if isinstance(decorator, ast.Call) else None
        kind = _contract_kind(decorator if call is None else call.func, names, imports)
        if kind is None:
            continue
        if call is None or not call.args:
            errors.append(_tag_error(file, decorator.lineno, f'@{kind.value} needs a requirement ID and a predicate, for example `@{kind.value}("REQ-3.1", lambda result, **_: ...)`.'))
            continue
        argument = call.args[0]
        if not (isinstance(argument, ast.Constant) and isinstance(argument.value, str)):
            errors.append(_tag_error(file, argument.lineno, f"@{kind.value} needs the requirement ID as a string literal first, but this one is `{ast.unparse(argument)}`."))
            continue
        reference = _valid_reference(argument.value, file, argument.lineno)
        if reference is None:
            errors.append(_invalid_id_error(argument.value, file, argument.lineno))
            continue
        contracts.append(ContractTag(kind=kind, reference=reference))
    return DefinitionTags(tagged=bool(contracts or errors), references=tuple(contract.reference for contract in contracts), errors=tuple(errors), contracts=tuple(contracts))


def _contract_kind(node: ast.expr, names: dict[str, ContractKind], imports: ImplementsImports) -> ContractKind | None:
    if isinstance(node, ast.Name):
        return names.get(node.id)
    if isinstance(node, ast.Attribute) and node.attr in CONTRACT_NAMES:
        module_name = _dotted_name(node.value)
        if module_name is not None and module_name in imports.module_names:
            return CONTRACT_NAMES[node.attr]
    return None


def _trailing_def_tag(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, comments: dict[int, CommentTag]) -> CommentTag | None:
    """Return the trailing comment on the definition's `def` or `class` line, or None (3.13)."""
    comment = comments.get(node.lineno)
    return comment if comment is not None and comment.trailing else None


def _comment_tag(text: str, file: str, line: int, trailing: bool) -> CommentTag:
    references: list[SpecReference] = []
    errors: list[ScanError] = []
    for item in text.split(","):
        candidate = item.strip()
        reference = _valid_reference(candidate, file, line)
        if reference is None:
            errors.append(_invalid_id_error(candidate, file, line))
        else:
            references.append(reference)
    return CommentTag(references=_unique(references), errors=tuple(errors), trailing=trailing)


def _valid_reference(text: str, file: str, line: int) -> SpecReference | None:
    """Return the reference that `text` names, or None when it is not a valid tag ID."""
    if QUALIFIED_ID_PATTERN.fullmatch(text) is None:
        return None
    spec, _, requirement_id = text.rpartition("/")
    return SpecReference(spec=spec or None, requirement_id=requirement_id, location=Location(file=file, line=line))


def _unique(references: list[SpecReference]) -> tuple[SpecReference, ...]:
    """Keep the first reference for each spec and requirement ID, in the order given."""
    seen: set[tuple[str | None, str]] = set()
    kept: list[SpecReference] = []
    for reference in references:
        key = (reference.spec, reference.requirement_id)
        if key not in seen:
            seen.add(key)
            kept.append(reference)
    return tuple(kept)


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


def _invalid_id_error(text: str, file: str, line: int) -> ScanError:
    return _tag_error(file, line, f"{text!r} is not a valid requirement ID. {EXPECTED_ID}")


def _tag_error(file: str, line: int, message: str) -> ScanError:
    return ScanError(kind=ErrorKind.TAG, message=message, location=Location(file=file, line=line))

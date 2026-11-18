"""Revenant's runtime: the `@implements` tag and the `@requires` and `@ensures` contracts.

Revenant never imports or runs scanned code; it reads tags from source. The decorator
exists so that tags are ordinary Python, so that a malformed ID fails as soon as the
tagged module is imported, and so that each tagged object carries its requirement IDs
for later runtime features.

This module imports only the Python standard library, so a tagged application does not
load Revenant's own dependencies. The ID patterns live here so that the scanner and the
decorator accept exactly the same IDs.
"""

import functools
import inspect
import os
import re
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

T = TypeVar("T")

REQUIREMENT_ID_PATTERN = re.compile(r"REQ-\d+(?:\.\d+)*", re.ASCII)
"""A plain requirement ID, such as `REQ-1` or `REQ-1.2`. Use with `fullmatch`."""

QUALIFIED_ID_PATTERN = re.compile(r"(?:[a-z0-9]+(?:-[a-z0-9]+)*/)?REQ-\d+(?:\.\d+)*", re.ASCII)
"""A tag reference: a requirement ID, optionally prefixed by a spec name and `/`."""

REQUIREMENTS_ATTRIBUTE = "__revenant_requirements__"
"""The attribute in which `implements` records the IDs on the tagged object."""

_EXPECTED_FORM = "REQ-<number>[.<number>...], optionally prefixed by a spec name and '/', for example 'candy-ledger/REQ-1.2'"


# spec: drift-detector-core/REQ-3.1, drift-detector-core/REQ-3.2, drift-detector-core/REQ-3.3
def implements(*requirement_ids: str) -> Callable[[T], T]:
    """Tag a function or class with the requirements it implements.

    Usage: `@implements("REQ-1.2")`, `@implements("REQ-1.2", "REQ-3")` or
    `@implements("candy-ledger/REQ-1.2")`.

    The decorator returns the decorated object itself, never a wrapper, so behaviour,
    signature and identity are unchanged. It records the IDs in the object's own
    `__revenant_requirements__` attribute; stacked `implements` decorators add to it
    without duplicates. An object that cannot take attributes, such as a builtin, is
    returned unchanged without the record.

    Raises:
        ValueError: if no ID is given, or an ID is not a string in the expected form.
    """
    if not requirement_ids:
        raise ValueError(f"implements() needs at least one requirement ID: {_EXPECTED_FORM}.")
    for requirement_id in requirement_ids:
        if not isinstance(requirement_id, str) or QUALIFIED_ID_PATTERN.fullmatch(requirement_id) is None:
            raise ValueError(f"implements() got a malformed requirement ID {requirement_id!r}. Expected {_EXPECTED_FORM}.")

    def decorate(target: T) -> T:
        try:
            recorded = vars(target).get(REQUIREMENTS_ATTRIBUTE, ())
        except TypeError:
            return target
        try:
            setattr(target, REQUIREMENTS_ATTRIBUTE, tuple(dict.fromkeys((*recorded, *requirement_ids))))
        except (AttributeError, TypeError):
            pass
        return target

    return decorate


# Contracts: Design by Contract on acceptance criteria (contracts spec).

CONTRACTS_ATTRIBUTE = "__revenant_contracts__"
"""The attribute in which `requires` and `ensures` record `(kind, requirement ID)` pairs on the decorated function."""

SWITCH_VARIABLE = "REVENANT_CONTRACTS"
"""Set to `off` before the decorated module is imported to return functions undecorated, with no per-call cost."""

_CRITERION_HEADING = re.compile(r"### Requirement (\d+)\b")
_CRITERION_ITEM = re.compile(r"(\d+)\.\s+(.*)")


# spec: contracts/REQ-3.1, contracts/REQ-3.2
class ContractViolation(AssertionError):
    """A precondition or postcondition tied to an acceptance criterion failed.

    Attributes: `requirement_id` (as written in the decorator), `kind` (`precondition` or
    `postcondition`), `function` (the qualified name) and `criterion` (the criterion's text,
    or None when the spec could not be found).
    """

    def __init__(self, requirement_id: str, kind: str, function: str, criterion: str | None) -> None:
        self.requirement_id = requirement_id
        self.kind = kind
        self.function = function
        self.criterion = criterion
        where = f"{requirement_id} ({kind} of {function})"
        super().__init__(f"{where}: {criterion}" if criterion else f"{where} failed. The criterion text was not found in a .kiro/specs folder.")


# spec: contracts/REQ-1.1, contracts/REQ-1.2, contracts/REQ-2.1, contracts/REQ-4.1
def requires(requirement_id: str, predicate: Callable[..., object]) -> Callable[[T], T]:
    """Check a precondition before each call: `predicate` receives the call's arguments by name, with defaults applied.

    Usage: `@requires("candy-ledger/REQ-5.1", lambda amount, **_: amount >= 1)`. A falsy result raises ContractViolation.
    """
    return _contract("precondition", requirement_id, predicate)


# spec: contracts/REQ-1.1, contracts/REQ-1.2, contracts/REQ-2.2, contracts/REQ-4.1
def ensures(requirement_id: str, predicate: Callable[..., object]) -> Callable[[T], T]:
    """Check a postcondition after each call: `predicate` receives the result first, then the arguments by name.

    Usage: `@ensures("candy-ledger/REQ-3.1", lambda result, **_: result.count >= 0)`. A falsy result raises ContractViolation.
    """
    return _contract("postcondition", requirement_id, predicate)


def _contract(kind: str, requirement_id: str, predicate: Callable[..., object]) -> Callable[[T], T]:
    name = "requires" if kind == "precondition" else "ensures"
    if not isinstance(requirement_id, str) or QUALIFIED_ID_PATTERN.fullmatch(requirement_id) is None:
        raise ValueError(f"{name}() got a malformed requirement ID {requirement_id!r}. Expected {_EXPECTED_FORM}.")
    if not callable(predicate):
        raise TypeError(f"{name}() needs a predicate, such as `lambda result, **_: result.count >= 0`, after the requirement ID.")

    def decorate(function: T) -> T:
        if not callable(function):
            raise TypeError(f"@{name} decorates functions and methods only.")
        if os.environ.get(SWITCH_VARIABLE, "").strip().lower() == "off":
            _record(function, kind, requirement_id)
            return function
        signature = inspect.signature(function)
        qualified = getattr(function, "__qualname__", repr(function))

        def check(arguments: dict[str, object], result: object = None) -> None:
            passed = predicate(**arguments) if kind == "precondition" else predicate(result, **arguments)
            if not passed:
                raise ContractViolation(requirement_id, kind, qualified, _criterion_text(function, requirement_id))

        def bound(args: tuple[object, ...], kwargs: dict[str, object]) -> dict[str, object]:
            call = signature.bind(*args, **kwargs)
            call.apply_defaults()
            return dict(call.arguments)

        if inspect.iscoroutinefunction(function):

            @functools.wraps(function)
            async def async_wrapper(*args: object, **kwargs: object) -> object:
                arguments = bound(args, kwargs)
                if kind == "precondition":
                    check(arguments)
                result = await function(*args, **kwargs)  # type: ignore[operator]
                if kind == "postcondition":
                    check(arguments, result)
                return result

            wrapper: Callable[..., object] = async_wrapper
        else:

            @functools.wraps(function)  # type: ignore[arg-type]
            def sync_wrapper(*args: object, **kwargs: object) -> object:
                arguments = bound(args, kwargs)
                if kind == "precondition":
                    check(arguments)
                result = function(*args, **kwargs)  # type: ignore[operator]
                if kind == "postcondition":
                    check(arguments, result)
                return result

            wrapper = sync_wrapper
        _record(wrapper, kind, requirement_id)
        return wrapper  # type: ignore[return-value]

    return decorate


def _record(target: object, kind: str, requirement_id: str) -> None:
    recorded = getattr(target, CONTRACTS_ATTRIBUTE, ())
    try:
        setattr(target, CONTRACTS_ATTRIBUTE, (*recorded, (kind, requirement_id)))
    except (AttributeError, TypeError):
        pass


# spec: contracts/REQ-5.1, contracts/REQ-5.2
def _criterion_text(function: object, requirement_id: str) -> str | None:
    """Find the criterion's text in the nearest `.kiro/specs` above the function's source file. Never raises.

    Called only when a contract fails, so passing calls never read a file.
    """
    try:
        source = inspect.getsourcefile(inspect.unwrap(function))  # type: ignore[arg-type]
        if source is None:
            return None
        spec, _, plain = requirement_id.rpartition("/")
        parts = plain.removeprefix("REQ-").split(".")
        for folder in Path(source).resolve().parents:
            specs = folder / ".kiro" / "specs"
            if not specs.is_dir():
                continue
            candidates = [specs / spec / "requirements.md"] if spec else sorted(specs.glob("*/requirements.md"))
            texts = [text for text in (_criterion_in(path, parts) for path in candidates if path.is_file()) if text]
            return texts[0] if len(texts) == 1 else None
        return None
    except Exception:  # the lookup is a courtesy for the message; it must never hide the violation
        return None


def _criterion_in(path: Path, parts: list[str]) -> str | None:
    """Return the text of requirement `parts[0]` (or its criterion `parts[1]`) in one requirements.md."""
    lines = path.read_text(encoding="utf-8").splitlines()
    inside = False
    in_criteria = False
    title = None
    for index, line in enumerate(lines):
        heading = _CRITERION_HEADING.match(line)
        if heading:
            inside = heading.group(1) == parts[0]
            in_criteria = False
            title = line.partition(":")[2].strip() or None if inside else None
            if inside and len(parts) == 1:
                return title or line.removeprefix("### ").strip()
            continue
        if not inside:
            continue
        if line.startswith("#### Acceptance Criteria"):
            in_criteria = True
            continue
        if line.startswith("#"):
            inside = False
            continue
        item = _CRITERION_ITEM.match(line)
        if in_criteria and item and len(parts) > 1 and item.group(1) == parts[1]:
            text = [item.group(2).strip()]
            for following in lines[index + 1 :]:
                if not following.strip() or _CRITERION_ITEM.match(following) or following.startswith("#"):
                    break
                text.append(following.strip())
            return " ".join(text)
    return None

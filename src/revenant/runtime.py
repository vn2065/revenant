"""Revenant's runtime tag: the `@implements` decorator.

Revenant never imports or runs scanned code; it reads tags from source. The decorator
exists so that tags are ordinary Python, so that a malformed ID fails as soon as the
tagged module is imported, and so that each tagged object carries its requirement IDs
for later runtime features.

This module imports only the Python standard library, so a tagged application does not
load Revenant's own dependencies. The ID patterns live here so that the scanner and the
decorator accept exactly the same IDs.
"""

import re
from collections.abc import Callable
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

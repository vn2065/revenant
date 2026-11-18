# Design Document: contracts

## Overview

The contracts live in `revenant.runtime`, beside `implements`, so a tagged application still imports the standard library only. The scanner reads them in `code_scanner/tags.py`, next to the `implements` reader, and records them on each code element (drift-detector-core Requirement 22). The engine resolves them into the report's `enforced` list, and the graveyard shows that list.

## Decisions

- **One ID per contract.** A contract checks one criterion, so it names one ID. Several criteria take several contracts.
- **The criterion text is never copied into the code.** Copying it would create the very drift Revenant exists to catch. The text is read from the spec when a contract fails, and only then (Requirement 5).
- **`ContractViolation` subclasses `AssertionError`.** A broken contract is a bug, not an expected error. Callers that catch `Exception` still see it, and it is not confused with validation errors such as FastAPI's 422.
- **Switching off happens at decoration time.** `REVENANT_CONTRACTS=off` returns the original function, so a disabled contract costs nothing per call, as running Python with `-O` removes `assert`.
- **Contracts are tags.** A contract traces its requirement and can be a GHOST, exactly like `@implements`, so a contract cannot silently point at a requirement that was deleted.

## Interfaces

Contract decorators and the violation (`runtime.py`).

Implements: REQ-1.1, REQ-1.2, REQ-2.1, REQ-4.1

```python
def requires(requirement_id: str, predicate: Callable[..., object]) -> Callable[[T], T]: ...
```

Implements: REQ-1.1, REQ-1.2, REQ-2.2, REQ-4.1

```python
def ensures(requirement_id: str, predicate: Callable[..., object]) -> Callable[[T], T]: ...
```

Implements: REQ-3.1, REQ-3.2

```python
class ContractViolation(AssertionError): ...
```

Scanner (`code_scanner/tags.py`).

Implements: REQ-6.1, REQ-6.2, REQ-6.3

```python
def read_contract_tags(decorators: list[ast.expr], imports: ImplementsImports, file: str) -> DefinitionTags: ...
```

## Graveyard

- The page reads `report.enforced`. A plot's sign gets the seal when any enforced ID equals or is a criterion of the plot's requirement.
- The tally adds "N enforced" when N is above zero. The drawer lists the contracts whose subject and file match the finding's code location.

## Testing

- `tests/test_contracts.py`: arguments and defaults, result first for `ensures`, async functions, signature kept for FastAPI, malformed ID and predicate, predicate exceptions propagate, the message with and without the spec, the switch, and no file read on a passing call.
- `tests/code_scanner/test_tags.py`: contract imports in every form, the ID read, errors, and contracts as tags.
- `tests/test_engine.py`: the `enforced` list and its order; GHOST for an unknown contract ID.
- Browser tests: the seal, the tally and the drawer list.
- `tests/examples/test_candy_ledger.py`: the example's contract, and the broken copy raising the violation by name.

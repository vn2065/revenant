# Requirements Document

## Introduction

contracts brings Design by Contract (Bertrand Meyer, Eiffel, 1986) back as an everyday practice for Kiro specs. A function can carry `@requires` and `@ensures` contracts tied to acceptance criteria. When a contract fails at run time, the error names the requirement and quotes the criterion, so a broken spec fails loudly, by name. Revenant's scanner reads contracts as tags, the report lists the enforced criteria (drift-detector-core Requirement 22), and the graveyard marks them.

Out of scope: class invariants, `old` values in postconditions, and contracts on classes.

## Glossary

- **Contract**: a `@requires` (precondition) or `@ensures` (postcondition) decorator from `revenant.runtime`, with a requirement ID and a predicate.
- **Predicate**: a callable that returns a truthy value when the contract holds.
- **Enforced criterion**: an acceptance criterion that at least one resolved contract names.

## Requirements

### Requirement 1: Contract decorators

**User Story:** As a developer, I want to attach a contract to a function with the ID of the criterion it checks, so that the spec is executable where it matters.

#### Acceptance Criteria

1. THE Runtime Module SHALL provide `requires(requirement_id, predicate)` and `ensures(requirement_id, predicate)`. A malformed ID SHALL raise `ValueError`, and a predicate that is not callable SHALL raise `TypeError`, when the decorator is created.
2. THE decorated function SHALL keep its name, docstring and signature as `inspect.signature` reports them, for plain and `async` functions, so that frameworks such as FastAPI see the original parameters.
3. THE decorated function SHALL record each contract as a `(kind, requirement ID)` pair in `__revenant_contracts__`.

### Requirement 2: Predicate arguments

**User Story:** As a developer, I want predicates to read the call's arguments by name, so that a contract is a one-line lambda.

#### Acceptance Criteria

1. WHEN a function with `@requires` is called, THE contract SHALL call the predicate before the function, with the bound arguments by name and the defaults applied.
2. WHEN a function with `@ensures` returns, THE contract SHALL call the predicate with the result as the first argument, followed by the bound arguments by name.

### Requirement 3: Violations

**User Story:** As a developer, I want a broken contract to name the requirement it protects, so that I know which part of the spec the code broke.

#### Acceptance Criteria

1. IF a predicate returns a falsy value, THEN THE contract SHALL raise `ContractViolation`, a subclass of `AssertionError`, carrying the requirement ID, the kind (`precondition` or `postcondition`), the function's qualified name and the criterion text.
2. THE message SHALL read `<requirement ID> (<kind> of <function>): <criterion text>`, or, when the text was not found, name the requirement ID and say that the criterion text was not found.
3. IF a predicate raises an exception, THEN THE contract SHALL let that exception propagate unchanged.

### Requirement 4: Turning contracts off

**User Story:** As an operator, I want to switch contracts off without changing code, so that production can skip the checks if it must.

#### Acceptance Criteria

1. WHEN the environment variable `REVENANT_CONTRACTS` is `off` at the time a contract decorates a function, THE decorator SHALL return the original function, with no wrapper and no per-call cost, and SHALL still record the contract.

### Requirement 5: Criterion text

**User Story:** As a developer, I want the violation to quote the criterion from the spec, without the text being copied into the code, so that the contract cannot drift from the spec.

#### Acceptance Criteria

1. WHEN a contract fails, THE Runtime Module SHALL look up the criterion text by searching upward from the function's source file for `.kiro/specs/<spec>/requirements.md`. For an unqualified ID it SHALL search every spec there and use the text only when exactly one spec defines the ID. A passing call SHALL NOT read any file.
2. IF the lookup finds no text, or fails for any reason, THEN THE violation SHALL name the requirement ID only, and the lookup SHALL NOT raise.
3. THE Runtime Module SHALL keep using the Python standard library only.

### Requirement 6: Contracts as tags

**User Story:** As a Revenant user, I want contracts to count as tags, so that a contract alone links code to its requirement.

#### Acceptance Criteria

1. THE Code Scanner SHALL read `requires` and `ensures` decorators through the same imports as `implements` (direct, aliased, `import *`, or through the runtime module), and SHALL take the first positional argument as the requirement ID. The predicate SHALL NOT be read.
2. A contract's requirement ID SHALL trace its requirement like an `@implements` tag, and an ID that no spec defines SHALL be a GHOST.
3. IF a contract's first argument is missing, not a string literal, or not a valid ID, THEN THE Code Scanner SHALL report a `tag` error at its line.

### Requirement 7: Enforced criteria in the graveyard

**User Story:** As a reader of the graveyard, I want to see which requirements are enforced by contracts, so that I know which ones fail loudly.

#### Acceptance Criteria

1. THE sign of a plot whose requirement, or one of its criteria, is enforced SHALL show a seal reading "Enforced".
2. WHEN at least one criterion is enforced, THE tally SHALL show the number of enforced criteria.
3. THE drawer of a finding SHALL list the contracts on that finding's code, each with its kind and requirement ID.

### Requirement 8: Example

**User Story:** As a demo presenter, I want the example to carry a real contract, so that the demo can break it on camera.

#### Acceptance Criteria

1. THE `eat_candy` endpoint of `examples/candy_ledger` SHALL carry `@ensures("candy-ledger/REQ-3.1", ...)` checking that the count never goes below zero, on the main branch and on `haunted`.
2. THE test suite SHALL break that guarantee in a copy of the example and check that the violation names `candy-ledger/REQ-3.1` and quotes its criterion.

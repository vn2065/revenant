# Implementation Plan: contracts

Built after the Kiro credits ran out, following the same steering docs and conventions: one commit per task, qualified tags (`contracts/REQ-x`), and the whole suite passing with warnings as errors.

- [x] 1. Runtime contracts
  - `requires`, `ensures`, `ContractViolation` and the lazy criterion lookup in `runtime.py`, standard library only.
  - Tests in `tests/test_contracts.py`.
  - _Requirements: 1, 2, 3, 4, 5_

- [x] 2. Scanner and report
  - `read_contract_tags` in `tags.py`; contracts recorded on code elements; `enforced_criteria` in `engine.py`; the ENFORCED line in the Markdown report (drift-detector-core Requirement 22).
  - Tests: tags, engine order, GHOST for unknown IDs, JSON field.
  - _Requirements: 6; drift-detector-core 22_

- [x] 3. Graveyard
  - Seal on enforced signs, "N enforced" in the tally, contracts listed in the drawer.
  - Browser tests.
  - _Requirements: 7_

- [ ] 4. Example
  - `@ensures("candy-ledger/REQ-3.1", ...)` on `eat_candy` (main and haunted), and a test that breaks the guarantee in a copy and sees the violation by name.
  - _Requirements: 8_

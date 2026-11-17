# Seeded drift in candy_ledger

The `haunted` branch seeds the four drifts below into `examples/candy_ledger/`, and nothing else. `main` has no seeded drift. The end-to-end tests in `tests/examples/test_candy_ledger.py` and the final demo check this table against a scan of each branch.

| # | Drift | Change on the haunted branch | Finding ID | Status | Severity |
| --- | --- | --- | --- | --- | --- |
| 1 | Signature | `eat_candy` default changed from `amount: int = 1` to `amount: int = 2` in `candy_ledger/routes.py` | `candy-ledger/REQ-3.1/eat_candy` | HAUNTED | low |
| 2 | Schema | `CandyItem.kind` annotation changed from `str` to `int` in `candy_ledger/models.py` | `candy-ledger/REQ-1.1/CandyItem` | HAUNTED | medium |
| 3 | Dead interface | `stock_summary` endpoint removed from `candy_ledger/routes.py`; its declaration stays in the design | `candy-ledger/REQ-4.1/stock_summary` | DEAD | high |
| 4 | Ghost tag | `# spec: candy-ledger/REQ-9` added above `_require` in `candy_ledger/routes.py` | `ghost/candy_ledger/routes.py/_require/candy-ledger/REQ-9` | GHOST | medium |

Expected results:

- Scan of the haunted branch: 2 HAUNTED, 1 DEAD, 1 GHOST, UNTRACED 0, exit 1.
- Scan of `main`: ALIVE findings only, UNTRACED 0, exit 0.
- Requirement 5 ("Reject small amounts") has no interface. A `# spec:` comment above `eat_candy` traces it. That is not drift: it gives one ALIVE finding on both branches, so the haunted branch has five ALIVE findings, not four.

When a drift is added, changed or removed, update this file in the same change.

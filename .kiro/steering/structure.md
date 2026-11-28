---
inclusion: fileMatch
fileMatchPattern: "src/**"
---

# Structure: Revenant

## Layout

```text
src/
  revenant/
    spec_parser/    # parse Kiro spec markdown (requirements.md, design.md)
    code_scanner/   # scan Python code with ast and tokenize; find spec tags
    drift/          # link, pair and compare; classify ALIVE, HAUNTED, DEAD, GHOST; count UNTRACED
    fixes/          # fixes in either direction (spec to match code, or code to match spec)
    report/         # render results as JSON (machine) or Markdown (human)
    models.py       # shared Pydantic models: shapes, spec model, findings, report
    project.py      # find specs and Python files; read files (the only file reads on the detection path)
    engine.py       # run a scan end to end; the public Python entry point
    runtime.py      # tiny runtime module with the @implements decorator
    cli.py          # Typer entry point: revenant scan, revenant fix, revenant mcp
    mcp_server.py   # MCP server (optional mcp extra): revenant_scan and revenant_fix tools over stdio
examples/
  candy_ledger/     # small FastAPI sample app, the demo target; drift is seeded on the haunted branch
    .kiro/specs/    # its own Kiro specs
tests/              # mirrors the src layout; one test file per module
  examples/         # end-to-end tests of examples/candy_ledger, on main and the haunted branch
```

## Rules

- `spec_parser/`, `code_scanner/` and `drift/` form the detection path. Keep them deterministic and never call an LLM from them. LLM-drafted fix suggestions belong in `fixes/` only.
- The drift in `examples/candy_ledger/` is deliberate. Never fix it unless explicitly asked. The full rules are in `.kiro/steering/examples.md`.

## Tests

Mirror the src layout, with one test file per module:

- `src/revenant/<package>/<module>.py` -> `tests/<package>/test_<module>.py`
- `src/revenant/<module>.py` -> `tests/test_<module>.py` (for example `cli.py` and `runtime.py`)

## Naming

- snake_case module names.
- Descriptive names with no abbreviations (`requirement`, not `req`).

---
inclusion: always
---

# Tech: Revenant

## Stack

Python 3.11 or later (`requires-python = ">=3.11"`), with Pydantic v2 for models, Typer for the CLI, and pytest + Hypothesis for tests. 3.11 is the floor because the models use `enum.StrEnum`, added in 3.11. Development uses the installed Python 3.11.

## Deterministic detection

- The detection path must be deterministic: the same spec and code always produce the same result.
- Never use an LLM to decide whether drift exists.
- LLMs may only draft fix suggestions, and those are always labelled as suggestions.

## Parsing

- Parse code with the standard library `ast` module. `ast` drops comments, so find `# spec:` comments with the standard library `tokenize` module.
- From Python 3.12, `tokenize` splits an f-string into several tokens instead of one `STRING` token. Code that walks tokens must work with both forms.
- Parse spec markdown with a small hand-written parser. No heavy dependencies, so no third-party markdown library.

## Spec tags

- Main form: `@implements("REQ-1.2")`. It accepts multiple IDs: `@implements("REQ-1.2", "REQ-3.1")`.
- `implements` lives in `revenant.runtime`, a tiny module that imports only the standard library.
- Fallback: a `# spec: REQ-1.2` comment directly above a `def` or `class`, or directly above its first decorator. Only decorator lines may come between the comment and the `def` or `class`; a blank line or other code breaks the link. One comment may list several IDs separated by commas. A `# spec:` comment at the end of a `def` or `class` line, including the first line of a multi-line signature, is also a tag of that definition. At the end of any other code line it is not a tag, and the scan warns about it.
- IDs must fully match `REQ-\d+(\.\d+)*`. A tag may qualify an ID with its spec folder name: the full tag reference must match `(?:[a-z0-9]+(?:-[a-z0-9]+)*/)?REQ-\d+(?:\.\d+)*`, for example `candy-ledger/REQ-1.2`. Compile both patterns with `re.ASCII`, because in Python `\d` also matches non-ASCII digits.
- An unqualified ID resolves only when exactly one spec defines it. If several specs define it, the scan reports a tool error.
- The scanner reads tags from source only. It never imports or runs the scanned code.

## Testing

- Property-based tests with Hypothesis are required for the parsers.
- Pass recursive Hypothesis strategies (`st.recursive`) to `@given` directly. With Hypothesis 6.170 on Windows, drawing one through `st.data()` or inside `@st.composite` makes the pytest process hang after the tests finish.
- Test thoroughly after every task: cover every criterion the task lists, including edge cases and error paths; run the whole suite, where warnings count as errors; and run the task's demo or CLI check. A task is done only when all of it passes.

## CLI

Commands: `revenant scan` detects and reports drift. `revenant fix <finding-id> --direction spec|code` prints a fix for one HAUNTED finding, and writes it only when `--apply` is given. There is no separate `apply` command.

Exit codes for `revenant scan`, so it can run headless in CI:

- `0`: no drift.
- `1`: any HAUNTED, DEAD or GHOST finding.
- `2`: tool error, for example a spec that fails to parse.

`--fail-on` chooses which statuses cause exit 1. The default is all three: HAUNTED, DEAD and GHOST. The UNTRACED count never affects the exit code.

Exit codes for `revenant fix`: `0` when the fix was printed or applied, `2` on a tool error, for example an unknown finding ID or a finding that is not HAUNTED.

## Git

- Commit after each completed task in `tasks.md`, with a message that names the task and what it did, for example `Task 1.5: parse requirements.md into Requirement models`.
- Never change git config.

## Commands

- Set up: `py -3.11 -m venv .venv`, then `.venv\Scripts\python.exe -m pip install -e ".[dev]"`.
- Test: `.venv\Scripts\python.exe -m pytest`. For a long property-test run, add `--hypothesis-profile=thorough` (2,000 examples per property test).
- Run: `.venv\Scripts\revenant.exe --help`, or `.venv\Scripts\python.exe -m revenant --help`.

## Output formats

- JSON for machines.
- Markdown for humans.

## Dependencies

Keep dependencies minimal. Every new dependency needs a one-line justification in this list. Add the line in the same change that adds the dependency.

- `hatchling` (build): builds the package from `src/` and supports `pip install -e`.
- `pydantic` (v2): data models.
- `typer`: CLI.
- `pytest` (dev): test runner.
- `hypothesis` (dev): property-based tests, required for the parsers.
- `httpx2` (dev): the client that Starlette's `TestClient` uses. Starlette warns about plain `httpx` and expects `httpx2`, so the live server's routes can be tested in-process.
- `playwright` (dev): drives the installed Microsoft Edge (`channel="msedge"`) for the graveyard browser tests (`pytest -m browser`). The `revenant` package does not depend on it.
- `fastapi` (`graveyard` extra, and dev): serves the live graveyard (`revenant graveyard`), runs the `examples/candy_ledger` sample app, and lets a test check that `@implements` leaves its endpoints intact. The core `revenant` package does not depend on it.
- `uvicorn` (`graveyard` extra, and dev): runs the live graveyard's server on 127.0.0.1. Imported only when `revenant graveyard` runs.
- `mcp` (`mcp` extra, and dev): the Model Context Protocol SDK. `revenant mcp` serves `revenant_scan` and `revenant_fix` over stdio with its `FastMCP` class. Pinned to 1.x (`>=1.30,<2`) because 2.x renamed `FastMCP` to `MCPServer`. Imported only by `mcp_server.py`, which the CLI loads when `revenant mcp` runs.


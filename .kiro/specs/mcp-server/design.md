# Design Document: mcp-server

## Overview

`revenant mcp` starts a stdio server built with the `mcp` library's `FastMCP` class. It registers two tools. `revenant_scan` calls `engine.scan_project` and returns the JSON report. `revenant_fix` calls `engine.fix_finding`, a new function that holds the logic `revenant fix` used to have inline: look up the finding, check it is HAUNTED, get its plan, and write the plan when asked. The CLI and the server both call it, so a fix cannot differ between them.

The `mcp` library is imported only by `src/revenant/mcp_server.py`. The CLI imports that module inside the `mcp` command, so a missing extra shows a message instead of a traceback. The detection path (`spec_parser`, `code_scanner`, `drift`) and the fix modules do not change.

## Decisions

- **The `mcp` 1.x line, pinned below 2.** `mcp` 2.x renamed `FastMCP` to `MCPServer` and changed other APIs, and the SDK itself points v1 code at `mcp<2`. The extra is `mcp>=1.30,<2`, the release this design was checked against. Reason: the `FastMCP` API in 1.x is the one that tutorials and the SDK's own examples use.
- **`revenant_fix` takes `path`.** The request named `revenant_fix(finding_id, direction, apply)`. A fix always runs against one project, and without `path` it would run against the server's working directory, which the agent cannot see. The argument defaults to `.`, as `revenant fix --path` does. Reason: a fix must name its project, and the CLI already does so.
- **Results are JSON text.** The scan tool returns the same JSON that `revenant scan --format json` writes. The fix tool returns an object with the finding ID, direction, `applied`, target file, notes and diff. Reason: an agent reads both as data, and the scan output stays byte-identical to the command line.
- **A scan error is a result, and a refusal is a failed call.** Scan errors belong in the report's `errors` list, as the JSON report already has them. A fix that cannot be given or written fails the call with its reason, because the agent asked for something that did not happen. Reason: the agent needs one clear signal that a write did not happen.
- **Writing is opt-in twice.** `apply` defaults to false, and `.kiro/settings/mcp.json` auto-approves only `revenant_scan`. Reason: a fix changes a file, so Kiro asks before each `revenant_fix` call.
- **`fix_finding` is the single fix path.** `revenant fix` calls it and then prints the same text as before. Reason: the requirement that the two agree is only testable if they share the code. `FixRefused` carries the scan's errors, so the command prints them as it did before.
- **Standard output belongs to the protocol.** Nothing on the server's path prints. Logs go to standard error. The stdio round-trip test fails if a stray line reaches standard output.
- **Tools are synchronous.** `FastMCP` runs a synchronous tool on the server's event loop, so one call runs at a time. Reason: this is a single-user local server, and calls are not concurrent.
- **Config uses the venv's executable path.** `revenant` is not on PATH on this machine, and Kiro documents that the `command` must resolve on PATH without mentioning relative paths. The workspace config therefore names `.venv\Scripts\revenant.exe` by absolute path. Reason: it works here. Another machine needs its own path, or the `revenant` command on PATH, in its user-level config.

## Architecture

| Module | Responsibility | Requirements |
| --- | --- | --- |
| `src/revenant/mcp_server.py` | The two tools, the server builder, and the stdio entry point | 1.1, 1.2, 1.4, 3, 4, 5.1 |
| `src/revenant/engine.py` | `fix_finding` and `FixRefused`, the one fix path for the CLI and the server | 4.2, 4.4, 4.5, 5.2 |
| `src/revenant/cli.py` | `revenant mcp` (missing-extra message) and `revenant fix` on `fix_finding` | 1.3, 5.2 |
| `pyproject.toml` | The `mcp` extra and its place in `dev` | 2 |
| `.kiro/settings/mcp.json` | The workspace server entry and its auto-approve list | 6 |
| `tests/test_mcp_server.py` | Tools, server, stdio round trip, and design conformance | 1, 3, 4, 5.1, 7 |
| `tests/test_engine.py` | `fix_finding` cases and its design conformance | 4, 5.2 |
| `tests/test_cli.py` | `revenant mcp` without the extra, and `fix` output | 1.3, 5.2 |

`mcp_server.py` imports `engine`, `report.json_report` and `models`. Nothing in the detection path imports `mcp_server`, so `test_the_detection_path_imports_no_network_or_llm_module` and the file-system test stay unchanged.

## Error handling

- A `path` that is not an existing folder raises `ValueError`, which `FastMCP` turns into an error result that names the path.
- `fix_finding` raises `FixRefused` for an unknown ID, a finding that is not HAUNTED, a missing proposal, a scan with errors, and an `ApplyError` from the writer. The message is the reason. `FixRefused.errors` holds the scan's errors when the scan failed, so the CLI can print each one as before.
- An unknown `direction` raises `ValueError` before any scan runs.

## Interfaces

Server and tools (`src/revenant/mcp_server.py`).

Implements: REQ-1.1, REQ-1.2

```python
def run_stdio() -> None: ...
```

Implements: REQ-1.4

```python
def build_server() -> FastMCP: ...
```

Implements: REQ-3.1, REQ-3.2, REQ-3.3, REQ-3.4, REQ-5.1

```python
def revenant_scan(path: str) -> str: ...
```

Implements: REQ-4.1, REQ-4.3, REQ-4.6, REQ-5.1

```python
def revenant_fix(finding_id: str, direction: str, apply: bool = False, path: str = ".") -> str: ...
```

Command line (`src/revenant/cli.py`).

Implements: REQ-1.3

```python
def mcp_command() -> None: ...
```

Shared fix path (`src/revenant/engine.py`).

Implements: REQ-4.2, REQ-4.4, REQ-4.5, REQ-5.2

```python
def fix_finding(project_root: Path, finding_id: str, direction: Direction, apply: bool) -> FixPlan: ...
```

## Testing

- `tests/test_mcp_server.py` checks that the server offers exactly the two tools, that `revenant_scan` returns the bytes of `render_json`, that it is identical across two runs, that a missing folder and a scan error behave as the requirements say, and that no file changes. It checks that `revenant_fix` without `apply` writes nothing, with `apply` writes the same file that `revenant fix --apply` would, and refuses each case in Requirement 4 without writing. A stdio test starts `python -m revenant mcp` in a subprocess and calls both tools through the `mcp` client.
- `tests/test_engine.py` checks `fix_finding` for each refusal and for both directions, and its conformance with the design.
- `tests/test_cli.py` checks the `mcp` command's message and exit code without the extra, and that `fix` still prints the same text.
- Requirement 7 is tested by scanning the repository and asserting zero HAUNTED, DEAD and GHOST findings and no `mcp-server/` entry in the UNTRACED list.
- Requirements 2 and 6 are tested by reading `pyproject.toml` and `.kiro/settings/mcp.json`.
- Each conformance test compares a declared function with its implementation, as the drift-detector-core tests do: the arguments and the return annotation match `ast.unparse`, and the recorded `implements` IDs equal the design's `Implements:` line.

# Implementation Plan: mcp-server

Built with the same conventions as the other specs: one commit per task, subject `Task X.Y: ...`, the progress note updated in the same commit, and the whole suite passing with warnings as errors. Tests live in `tests/test_mcp_server.py` (one file per module), with additions to `tests/test_engine.py` and `tests/test_cli.py`. Each task's tests include the design conformance test for the functions it declares.

- [x] 1. Optional extra
  - Add the `mcp` extra (`mcp>=1.30,<2`) to `pyproject.toml`, and to `dev`. Add its justification line to tech.md and the new module to the layout in structure.md.
  - Tests: the extra is optional and `dev` includes it, read from `pyproject.toml`.
  - _Requirements: 2.1, 2.2_

- [x] 2. Shared fix path
  - `FixRefused` and `fix_finding` in `engine.py`. `revenant fix` calls `fix_finding` and prints what it printed before, with the same exit codes.
  - Tests in `tests/test_engine.py`: each refusal, both directions, nothing written without `apply`, the write with `apply`, and the conformance of `fix_finding`. The existing `fix` tests in `tests/test_cli.py` must pass unchanged.
  - _Requirements: 4.2, 4.4, 4.5, 5.2_

- [x] 3. Scan tool
  - `revenant_scan(path)` in `src/revenant/mcp_server.py`, calling `scan_project` and returning `render_json`. A `path` that is not a folder raises `ValueError`.
  - Tests: the bytes equal `render_json` for a scan, two runs give identical text, a scan error stays in the report, a missing folder fails, and no file changes. Conformance of `revenant_scan`.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 5.1_

- [x] 4. Fix tool
  - `revenant_fix(finding_id, direction, apply, path)`: the JSON object, the direction check, and `fix_finding` for the fix itself.
  - Tests: no write without `apply`; `apply` writes the file `revenant fix --apply` writes and returns `applied: true`; a refusal for an unknown ID, a finding that is not HAUNTED, a missing proposal, and a scan with errors, each writing nothing; an unknown direction; the default `path`. Conformance of `revenant_fix`.
  - _Requirements: 4.1, 4.3, 4.6, 5.1_

- [x] 5. Server and stdio
  - `build_server()` registers the two tools; `run_stdio()` runs it on stdio.
  - Tests: the server lists exactly `revenant_scan` and `revenant_fix`. A subprocess runs `python -m revenant mcp`, and an `mcp` client initialises it, lists the tools, calls the scan tool, and gets the same text as `render_json`. The round trip fails if anything but protocol lines reaches standard output. Conformance of `build_server` and `run_stdio`.
  - _Requirements: 1.1, 1.2, 1.4_

- [x] 6. `revenant mcp` command
  - `mcp_command` in `cli.py` imports the server lazily. When the `mcp` package is missing, it writes a message that names `revenant[mcp]` to standard error and exits with 2.
  - Tests in `tests/test_cli.py`: the command is listed in `--help`, and without the package (simulated by setting `sys.modules["mcp"]` to None in a subprocess) it prints the message and exits with 2. Conformance of `mcp_command`.
  - _Requirements: 1.3_

- [x] 7. Kiro configuration
  - `.kiro/settings/mcp.json` with the server `revenant` running `revenant mcp` from the venv, and `autoApprove` listing `revenant_scan` only.
  - Tests: the file parses, names the server, runs `mcp` as its only argument, and auto-approves the scan tool but not the fix tool.
  - _Requirements: 6.1, 6.2_

- [x] 8. Self-check
  - Tests: scanning the repository reports no HAUNTED, DEAD or GHOST finding, and no requirement of this spec appears in the UNTRACED list.
  - Demo: the scan of the repository at the end of the slice, and one stdio call to `revenant_fix` on a temporary copy with a changed default. The copy's fix is applied, and its rescan is ALIVE only.
  - _Requirements: 7.1, 7.2_

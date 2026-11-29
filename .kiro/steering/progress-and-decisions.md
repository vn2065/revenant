---
inclusion: always
---
# Progress and design decisions: Revenant

This file is the project memory. Update it in the same commit as each task: add the task to the log, record each design decision with its reason, and record each limit found. Remove entries that stop being true.

## Current status

- mcp-server is done (`.kiro/specs/mcp-server`, tasks 1 to 8): `revenant mcp` serves `revenant_scan` and `revenant_fix` over stdio, from the optional `mcp` extra. Kiro connects to it through `.kiro/settings/mcp.json`, which runs `.venv\Scripts\revenant.exe` relative to the project folder.
- Slice 1 is done (tasks 1.1 to 1.14). Task 2, the save hook, is done. Its trigger is not yet verified (see Next).
- Slice 2 is done (tasks 3.1 to 3.12), a day ahead of its Nov 16 target. The Slice 2 spec update is committed as 6024ac0, and its amendment (Requirement 19, wording changes) as 11764b0. Its one mutation run (10 faults on the trailing-comment logic) is recorded in the 3.12 log row.
- Slice 3 is done (tasks 4.1 to 4.7). Its demo ran on a temporary copy of candy_ledger, and its mutation run over `code_scanner/` and `fixes/` caught all 12 faults.
- Slice 4 is done (tasks 5.1 to 5.4). `revenant fix` offers both directions and writes them with `--apply`. Its demo fixed one signature drift from the spec side and one schema drift from the code side, and the rescan was ALIVE only with exit 0. Its mutation run over `fixes/` caught all 12 faults.
- Slice 5 is done (tasks 6.1 to 6.5). The `haunted` branch (rebased onto main, so its commit hash changes with each rebase) seeds the four drifts of SEEDED_DRIFT.md, and the final demo gives 2 HAUNTED, 1 DEAD and 1 GHOST with exit 1. The repository scan has no HAUNTED findings, and its DEAD findings are only the eight spec-graveyard declarations.
- Tests: 1,594 pass with warnings as errors (last full run, after mcp-server task 8, browser tests in Playwright's Chromium via `REVENANT_BROWSER_CHANNEL=chromium`; locally they still default to Edge).
- The root scan reports ALIVE 109, HAUNTED 0, DEAD 0, GHOST 0, UNTRACED 23 (after mcp-server task 8). candy_ledger on main: ALIVE 8 and ENFORCED 1 (candy-ledger/REQ-3.1).
- Slice 2 numbering: 3.6 wording, 3.7 `--show-alive`, 3.8 warnings, 3.9 JSON, 3.10 trailing comment tags (new), 3.11 candy comment tags, 3.12 demo.
- spec-graveyard: requirements final (16 requirements), with design.md and tasks.md written in f3685a2. Task 1 (static report) is done: 1.1 page template and data, 1.2 messages from the shared wording, and 1.3 `scan --format html`. Task 2.1 (status appearance and night palette, 37652d2) is done, with browser tests. The user then asked for a redesign that ports `.kiro/specs/spec-graveyard/reference/graveyard-prototype.html`. Its spec is written (requirements, design and tasks, tasks 2.1 to 2.9). The redesign replaces the visuals of 2.1. The drift-detector-core tasks 7.1 (finding kind) and 7.2 (requirement titles) are done. The redesign tasks 2.2 to 2.8 are done: the ported page, the drawer with copy actions and live Resurrect, filters, keyboard and reduced motion. Next is 2.9 (acceptance on candy_ledger on main and haunted), then the live server. Its task 3.3 needs drift-detector-core task 5.2 (`apply_fix_plan`, done), and its task 1.2 needs task 3.6 (wording, done).
- The user asked on Nov 15 to finish Slices 3 to 5 that day, instead of the Nov 18 to 20 targets. spec-graveyard runs Nov 20 to 22, static mode first. A minimal "contracts" spec runs Nov 23 to 24. The Kiro Crew App is deferred unless time remains.
- Nov 17: the Kiro credits ran out. spec-graveyard tasks 3.3 to 3.6 and the `contracts` spec (tasks 1 to 4) were built with Claude, outside Kiro, following these steering docs and the specs' tasks. The Devpost write-up says so. Work returns to Kiro when the hackathon credits arrive.

## Task log

| Commit | Task | Result |
| --- | --- | --- |
| pending | Housekeeping | README trailer link now points at the new upload, https://youtu.be/WsCetKpXAdo; the old video was deleted |
| 6085fb7 | Housekeeping | README: CI badge, "Watch the trailer" (https://youtu.be/WsCetKpXAdo) and "Live demo" links under the title, then `docs/graveyard.png`; Quick start begins with `git clone`. The screenshot is `docs/index.html` (haunted) in headless Edge at 1280 × 870, scale 1, 231 KB, showing the HAUNTED, DEAD and GHOST stones |
| 6c539a5 | Housekeeping | First CI run on GitHub (run 46205807655, started by hand) failed 7 of 1,594 tests. Six CLI tests matched option names in Typer's error box, which Typer colours when `GITHUB_ACTIONS` is set; a `plain()` helper in `tests/test_cli.py` now strips ANSI codes first (reproduced locally with `GITHUB_ACTIONS=true`). The config test read the `.exe` command with `Path`, which on Linux keeps backslashes in the name; it now uses `PureWindowsPath`. Neither push to `main` started a CI run, so runs are started with `gh workflow run CI` |
| d7334d0 | Publishing | Public repository https://github.com/vn2065/revenant (description, and the topics kiro, kiroween, spec-driven-development, mcp, python, hackathon). `main` (024a76b) and `haunted` (f5cab7d) pushed after a full local run (1,594 passed); every commit has Vishwa as its only author and committer. GitHub Pages from `main` → `/docs` at https://vn2065.github.io/revenant/, first build succeeded. The first push started no CI run, so `ci.yml` gains `workflow_dispatch:`, and this commit's push runs CI |
| 024a76b | Housekeeping | README: the note to edit the MCP `command` path is gone, because the config now uses a relative path |
| cb80431 | Housekeeping | `.kiro/settings/mcp.json` uses the relative command `.venv\Scripts\revenant.exe` (edited by the user). Kiro restarted the server from the project folder, and `revenant_scan` on examples/candy_ledger returned 8 ALIVE from chat |
| 3979498 | Housekeeping | `docs/revenant.html` regenerated with `revenant scan . --format html` (written through `cmd` so the bytes are the CLI's own): ALIVE 109 in place of 100, with the mcp-server section. Two runs give identical bytes |
| 94f7b96 | Housekeeping | Checkboxes: mcp-server tasks 1 to 8; the parent tasks of drift-detector-core (1, 3, 4, 5, 6) and spec-graveyard (1, 2, 3), whose subtasks are all done. spec-graveyard task 4 stays open, because 4.4 (browser matrix) is not done |
| bc7fe36 | Task 8 | mcp-server 8: `test_the_repository_scan_has_no_drift_and_no_untraced_mcp_server_requirement` (Requirements 7.1, 7.2). Repository scan: ALIVE 109, HAUNTED 0, DEAD 0, GHOST 0, UNTRACED 23, exit 0, no `mcp-server/` ID untraced. Demo through Kiro's own MCP connection: a temporary copy of candy_ledger with `eat_candy`'s default changed to 2 gave one HAUNTED finding from `revenant_scan`; `revenant_fix` with `direction=code, apply=true` wrote it; the rescan was ALIVE 8 only with exit 0, and `routes.py` was byte-identical to the example's |
| a187a36 | Task 7 | mcp-server 7: `.kiro/settings/mcp.json` (written by the user; the agent's file tool is not allowed to write `.kiro/settings`) runs `revenant mcp` from the venv's `revenant.exe` by absolute path and auto-approves `revenant_scan` only. Kiro connected and listed both tools, and `revenant_scan` ran from chat on examples/candy_ledger (8 ALIVE). The relative path `.venv\Scripts\revenant.exe` was not tried, because the agent cannot edit the file, so the absolute path stays and README says to edit `command`. Tests read the file (Requirements 6.1, 6.2) |
| b398d66 | Task 6 | mcp-server 6: `revenant mcp` (`mcp_command` in `cli.py`) imports `run_stdio` only when it runs. When the `mcp` package itself is missing, it writes `pip install "revenant[mcp]"` to standard error and exits with 2. Other import errors are re-raised. Tests in `tests/test_cli.py`: the command is listed; without the package (a fresh process with `sys.modules["mcp"] = None`) it exits 2 with the message; the core commands still run without it (Requirement 1.3). The round trip in `tests/test_mcp_server.py` now also launches the real `python -m revenant mcp` (Requirement 1.1) |
| 9208736 | Task 5 | mcp-server 5: `build_server()` registers the two tools on `FastMCP("revenant")`; `run_stdio()` serves them over stdio. Tests: the server lists exactly the two tools; a client started with `python -c "...run_stdio()"` initialises, lists, scans, previews, applies, gets a refusal as an error result, and gets a folder error as an error result, with each reply matching the direct call (Requirements 1.1, 1.2, 1.4). The round trip fails if anything but protocol messages reaches standard output |
| 5d49cfa | Task 4 | mcp-server 4: `revenant_fix(finding_id, direction, apply=False, path=".")` returns a JSON object (finding ID, direction, `applied`, target file, notes, diff). `path` is an addition to the requested signature, so the fix runs on a named project and not on the server's working directory. A direction other than `code` or `spec` raises `ValueError` before any scan. Refusals from `fix_finding` pass through as failed calls. Tests cover no write without `apply`, the write with `apply` (followed by an ALIVE rescan), the default path, each refusal, and the design conformance of `revenant_fix` (Requirements 4.1, 4.3, 4.6, 5.1) |
| 8aedf1b | Task 3 | mcp-server 3: `revenant_scan(path)` in `src/revenant/mcp_server.py` returns `render_json` of `scan_project`. A path that is not a folder raises `ValueError` with the path as given. A scan error stays in the report and the call succeeds. Tests in `tests/test_mcp_server.py` cover identical output across runs, errors in the report, the folder check and no writes, plus the design conformance of `revenant_scan` (Requirements 3.1 to 3.4, 5.1) |
| 47ffc2c | Task 2 | mcp-server 2: `FixRefused` and `fix_finding` in `engine.py`, the one fix path. `revenant fix` now calls it and keeps its messages, exit codes and output; `FixRefused.errors` carries the scan errors so the command prints each one as before. Tests in `tests/test_engine.py` cover each refusal, both directions, nothing written without `apply`, the write, a failed write, and conformance (Requirements 4.2, 4.4, 4.5, 5.2). The conftest fixture `read_interfaces` now reads any design, and `mcp_server_design_interfaces` reads the mcp-server design |
| a387dfa | Task 1 | mcp-server 1: the `mcp` extra (`mcp>=1.30,<2`) in pyproject.toml, also in `dev`; the justification line in tech.md; `mcp_server.py` in structure.md. Tests in `tests/test_mcp_server.py` read pyproject (Requirements 2.1, 2.2) |
| 8b4abde | Spec | mcp-server: requirements (7), design with an Interfaces section, and tasks 1 to 8 (`.kiro/specs/mcp-server`). Six declarations (`run_stdio`, `build_server`, `mcp_command`, `revenant_scan`, `revenant_fix`, `fix_finding`) are DEAD until tasks 2 to 6 add their code, so the repository scan shows DEAD for them in the commits before those tasks. Requirements 2, 6 and 7 are traced by tests |
| 9eaa6f9 | contracts 4 | `eat_candy` carries `@ensures("candy-ledger/REQ-3.1", ...)`; a copy without the `max(0, ...)` guard raises ContractViolation naming the requirement and quoting its criterion. `haunted` rebased (conflict on the `eat_candy` lines resolved by keeping both the contract and the seeded default 2) |
| 437ca99 | contracts 3 | Graveyard: Enforced seal on signs, "N enforced" in the tally, contracts listed in the drawer |
| 1cf4a42 | contracts 2 | Scanner reads `requires`/`ensures` as tags; `CodeElement.contracts`; `Report.enforced`; ENFORCED line in Markdown (drift-detector-core Requirement 22) |
| 228db2f | contracts 1 | `contracts` spec; `requires`, `ensures`, `ContractViolation` and the lazy criterion lookup in `runtime.py` |
| 0d4f93a | spec-graveyard 3.6 | Timing test against a real uvicorn server on a copy of haunted: about 1.0 s from click to the end of the animation (budget 3 s) |
| ea0b9de | spec-graveyard 3.5 | Live polling, updates on change, errors in place of findings, the full resurrection (ectoplasm release 0.3 s + rise 0.5 s), 409 refreshes the data |
| a0304ca | spec-graveyard 3.4 | `revenant graveyard [PATH] --port 8666`; `serve` probes the port; `graveyard` extra (fastapi, uvicorn) |
| 72747b2 | spec-graveyard 3.3 | `live_fix` and `POST /api/fix`; `/api/report` carries messages and rescans only on a new layout stamp; `REVENANT_BROWSER_CHANNEL` switch for the browser tests |
| 022b77f | Planning | Steering docs (product, tech, structure, examples) and the drift-detector-core and drift-detector-hardening specs |
| 697e289 | Planning | Commit-author line removed from the Git section of tech.md |
| fb98170 | Planning | Python 3.11 target and slice dates in tasks.md |
| 88f947f | 1.1 | Project set up on Python 3.11 |
| f874bc4 | Process | Thorough testing after every task; warnings count as errors |
| 0e541b6 | 1.2 | Shared Pydantic models in models.py |
| b47b717 | 1.3 | Runtime module; models tagged with @implements |
| 225d4cc | 1.4 | Project file discovery and reading |
| c4b95df | 1.5 | requirements.md parser |
| 2a12269 | 1.6 | Annotation and default canonicalisation |
| f8661c1 | 1.7 | Signature and class-method extraction |
| 475fade | 1.8 | design.md parser and spec loader |
| 43dbf38 | 1.9 | Decorator tags and source scanner |
| f7baf1d | 1.10 | Linking, pairing, signature comparison, findings |
| fecb3b8 | 1.11 | Markdown report |
| 25ef86f | 1.12 | Engine and revenant scan |
| ec992b2 | 1.13 | candy_ledger example on main |
| 6df86da | 1.14 | Slice 1 demo checkpoint |
| 95328dd | 2 | Save hook |
| 745059c | 3.1 | Pydantic and dataclass field extraction |
| 948f12a | 3.2 | Model comparison by field name |
| eda8181 | 3.3 | DEAD findings, ALIVE findings for traced requirements, UNTRACED count |
| 038b6c8 | 3.4 | GHOST findings for references that no spec defines |
| 23a32e2 | 3.5 | `# spec:` comment tags, attached to the definition below them |
| 1aaec39 | 3.6 | Plain-language sentences in the Markdown report; the report written as UTF-8 bytes |
| 1b85200 | 3.7 | `--show-alive`: ALIVE findings hidden by default, with a count line at the end |
| 7411b6a | 3.8 | Warnings for unattached `# spec:` comments: a Markdown Warnings section, and a sentence in the DEAD hint of the definition after the comment |
| a960a2b | 3.9 | JSON report: every model field, a `message` after each difference's kind, and the `warnings` list; `--format json` |
| 97c6521 | Spec | Trailing spec comments (Requirements 3.13, 3.14, 19.6), task 3.10 added, new slice dates, mutation checks once per slice |
| c63f37c | 3.10 | Trailing comment tags: a comment at the end of a def or class line is a tag, and other trailing comments warn (Requirement 19.6) |
| 3c700e4 | 3.11 | candy_ledger uses both tag forms: `add_candy` has a `# spec:` comment above its route decorator and `list_candies` one above its def; the main scan stays ALIVE only |
| 134cc02 | 3.12 | Slice 2 demo checkpoint on temporary copies of candy_ledger (five checks pass). Slice 2 mutation run: 10 faults on the trailing-comment logic, all caught |
| 6024ac0 | Spec | Slice 2 spec update: plain-language differences, --show-alive, JSON message |
| ab97dc3 | Spec | spec-graveyard requirements draft (not final) |
| f3685a2 | Spec | spec-graveyard finalized: requirements (16), design and tasks |
| 11764b0 | Spec | drift-detector-core Requirement 19 (unattached comment warnings) and the wording amendment |
| b3b3743 | 4.1 | Renderer for signatures and classes (Requirement 16): one-line and wrapped signatures, `/` and `*` markers, Pydantic and dataclass field lines, round-trip property tests |
| 10fd05c | 4.2 | Signature and field-line patching in Python text (Requirement 11.2): `tokenize` span at bracket depth 0, `async` and indentation kept, comments kept, header compiled, field lines replaced, inserted and deleted |
| 12e0cb4 | 4.3 | Unified diffs with `a/` and `b/` paths, three lines of context, LF endings and the no-newline marker; `git apply --check` accepts them (Requirement 11.4) |
| 7d80d07 | 4.4 | Code-direction proposals (Requirements 11.1 to 11.3, 11.5, 11.6): signature and field-line rewrites, each re-extracted and compared with the declaration, with the rename and unresolved-name notes |
| 8f3b235 | 4.5 | Code proposals attached to HAUNTED findings and shown as diff blocks with their notes; a layout without a proposal gets a hint; reports stay byte-identical across runs (Requirements 11.7, 14.2, 14.4) |
| 9489f08 | 4.7 | Slice 3 demo on a temporary copy of candy_ledger: a changed default gave one HAUNTED finding, the printed fix applied with git, and the rescan was ALIVE only with exit 0. Slice 3 mutation run over `code_scanner/` and `fixes/`: 12 faults, all caught, and the unmodified copy passed |
| 4dd2e2e | 5.2 | Applying a fix plan (Requirements 12.3, 12.4): the base hash must still match, the BOM and line endings come back, the write goes through a temporary file and `os.replace`; mixed line endings are refused |
| d35b6da | 5.3 | `revenant fix --direction spec|code [--apply]`: both directions print; `--apply` writes the plan and prints the changed path; exit 0 on success and 2 on a tool error. Nothing is written without `--apply` (Requirements 12.1, 12.2, 12.3, 12.5) |
| 3cd73e4 | 6.3 | End-to-end example tests in `tests/examples/test_candy_ledger.py`: main has only ALIVE findings and exits 0; the haunted branch, extracted with `git archive` into a temporary folder, gives the seeded findings and exits 1; SEEDED_DRIFT.md names every seeded ID (Requirements 17.3, 17.5, 17.7) |
| 16f170a | 6.4 | Property tests in `tests/test_engine.py` (Requirements 5.5, 10.3, 15.1, 15.3): shuffling the file discovery order gives byte-identical JSON; blank lines and unrelated functions keep every finding ID. Both also pass under the thorough profile |
| df57e69 | Housekeeping | Markdown report: each non-ALIVE finding shows its ID; HAUNTED findings with proposals show the code and spec `--apply` commands, with `--path` when the scan folder is not `.` |
| pending | spec-graveyard 2.10 | Fixes found at scale (91 findings over three specs). Untraced count is a disclosure with `aria-expanded`, and its list wraps; the tally is not `nowrap`; the scene clips its fog; a 25-ID report opens at 1280 and 390 px with no sideways scroll (Requirements 3.3 to 3.5, 20.1, 20.2). Requirements 1.1, 4.1, 4.2, 5.6, 18.4, 19.5, 20 and 21 and design section "Fixes found at scale" were added in the same commit |
| pending | spec-graveyard 3.1 | Live server routes (`graveyard/server.py`): `create_app` refuses any Host other than `127.0.0.1:<port>` or `localhost:<port>` on every route; the fix route also refuses a foreign Origin and a missing or wrong token (compared in constant time). `GET /` renders `render_live_page`, `GET /api/layout` gives the stamp, `GET /api/report` the version and report. `POST /api/fix` answers 501 until task 3.3. `httpx2` is a dev dependency for Starlette's TestClient (Starlette warns about plain `httpx`, which the warnings-as-errors setting makes fatal). Requirements 9.4, 9.6, 10.2, 10.3 |
| pending | spec-graveyard 3.2 | Layout stamp and content version (graveyard/versions.py): the stamp hashes the sorted relative paths, sizes and modification times of the scanned files; the content version hashes the paths and bytes. Both use relative paths only, so a copy elsewhere gives the same content version (Requirements 10.4, 11.3, 11.4). Done before 3.1 because the routes need them |
| pending | spec-graveyard 3.7 to 3.9 | Headline drops a repeated noun ("Two interfaces are haunted, one is dead, ..."); names over 14 characters with no underscore shrink to 11 px, and over 20 to 9 px; spec sections sort problems first, by their worst plot, then severity, then name (Requirements 4.1, 18.5, 19.5). `product.md` now says the UI shows status words in sentence case. The tasks 2.12 to 2.16 are one commit because they share the same two asset files; the progress note is in the row for that commit |
| pending | spec-graveyard 2.9 | Static acceptance on candy_ledger: the page of the main scan shows "Everything is alive. Rest easy.", the fence says "No ghosts tonight.", and no sideways scroll at 1280 and 390 px. The haunted scan (extracted with `git archive`) shows the two interfaces, one interface and one ghost, a copy-command drawer with no apply button, and keyboard checks (Requirement 8.5) |
| pending | spec-graveyard 2.12 to 2.16 | Fix command on one line (`nowrap`, scrolls in its box); headline names interfaces or requirements (Requirement 19.5); sentence-case status words, with ALIVE's word visually hidden; names two lines high so signs align (the stone row is a fixed 172 px, since a DEAD stone's pit adds height); "No ghosts tonight." with a narrower fence column. Tasks 2.12 to 2.16 share `graveyard.js` and `graveyard.css`, so they are one commit rather than five |
| pending | spec-graveyard 2.11 | One section per spec, headed by its name (`h2`), including single-spec reports. Plots sort problems first: worst status (DEAD, HAUNTED, ALIVE), then highest severity, then numeric requirement ID (Requirements 4.1, 4.2). Also fixed: the arrow keys moved from the remembered stone instead of the focused one (found by the test) |
| pending | spec-graveyard redesign 2.3 to 2.8 | The reference prototype ported into the assets: moon, fog, plots with stones by kind, signs with titles, the outside column with wisps, the headline and tally, filters and search, the keyboard model, the drawer (What drifted, Where, Bring it back), copy actions in the static form and Resurrect in live mode, and reduced motion. 45 browser and page tests in Edge, 1,440 in total |
| b14d7b0 | drift-detector-core 7.1 and 7.2 | Finding kind (`function`, `method`, `class`, `model`, `requirement`) from the shape and name in `drift/kinds.py`, and `Report.requirement_titles` keyed `spec/REQ-N`, sorted, with untitled requirements left out. Requirements 20 and 21; the JSON report carries both. Needed by the graveyard redesign (spec-graveyard task 2.2) | Finding kind (`function`, `method`, `class`, `model`, `requirement`) from the shape and name in `drift/kinds.py`, and `Report.requirement_titles` keyed `spec/REQ-N`, sorted, with untitled requirements left out. Requirements 20 and 21; the JSON report carries both. Needed by the graveyard redesign (spec-graveyard task 2.2) |
| pending | spec-graveyard redesign 2.1 | Redesign spec and the reference prototype (`reference/graveyard-prototype.html`). Requirements 1 to 8, 10 and 12 revised; Requirements 17 to 19 added (stone shape by kind, plots and signs, headline and tally). Requirement IDs kept, so the design blocks and tags still line up. Tasks 2.2 to 2.9 replace the visual tasks of 2.1 |
| 37652d2 | spec-graveyard 2.1 | Status appearance and night palette: each headstone is a button with its status class and word; ALIVE is upright, HAUNTED has a flickering ghost (0.5, 1 or 2 flickers per second with dips of 15, 30 and 50 percent), DEAD is cracked over an open grave, GHOST drifts down the left edge on a 24 s loop from its FNV-1a offset. Browser tests in Edge (Requirements 1.1 to 1.7, 12.2) |
| d815c86 | spec-graveyard 1.3 | `revenant scan --format html` writes the static page to standard output as UTF-8, with the scan exit codes (0, 1, 2). The CLI imports no FastAPI or uvicorn, and 200 findings fit in 300 KB (Requirements 8.1, 8.6, 13.1, 14.1) |
| dc851f6 | spec-graveyard 1.2 | Messages from the shared wording: the page data gives, for each finding ID, the sentences `describe_difference` gives for its differences; a test checks each one against the Markdown report (Requirements 5.2, 8.3) |
| 093afb8 | spec-graveyard 1.1 | Page template and data: `render_static_page` embeds the report as escaped compact JSON in a template with one CSS and one JS placeholder each (Requirements 8.2, 8.3, 12.1, 12.3); tests for determinism, escaping, outside references, tokens and paths |
| pending | Housekeeping | MIT licence: a LICENSE file (Copyright 2026 Vishwa), and `license = "MIT"` with `license-files` in pyproject.toml. A wheel build records `License-Expression: MIT` and ships the file |
| 189d596 | Housekeeping | candy_ledger requirement 5 (no interface), traced by a `# spec:` comment above `eat_candy`. It is not drift: main and haunted each give one ALIVE finding for it. Haunted was rebased onto main and still has exactly the four seeded drifts |
| ba11854 | 6.5 | Final demo: on `haunted`, the scan gives 2 HAUNTED, 1 DEAD and 1 GHOST with severities and hints, exit 1; both fix proposals for eat_candy print without `--apply`, and nothing changes. On main, the repository scan has ALIVE 80, HAUNTED 0, DEAD 8 (spec-graveyard only), GHOST 0, and every drift-detector-core declaration is ALIVE (Requirements 17.5, 11.1) |
| rebased | 6.2 (on `haunted`) | Seeds the four drifts of SEEDED_DRIFT.md into examples/candy_ledger on the `haunted` branch only; `git diff --stat main haunted` lists those two files. Recorded on main with a separate commit (Requirement 17.4) |
| 5b70eb0 | 6.1 | `examples/candy_ledger/SEEDED_DRIFT.md` on main: the four drifts for the haunted branch, with the finding ID, status and severity each must produce (Requirement 17.6) |
| d5517f9 | 5.4 | Slice 4 demo on a temporary copy of candy_ledger with two drifts: the signature drift was fixed from the spec side and the schema drift from the code side, both with `--apply`; the rescan was ALIVE only with exit 0. Slice 4 mutation run over `fixes/`: 12 faults. The first run caught 11 and missed one (the spec plan's verification), so a forced-failure test was added, and the rerun caught 12 |
| ee35503 | 5.1 | Spec-direction proposals (Requirements 11.1, 11.5, 11.6): `spec_fix_plan` rewrites the declaration's block in design.md and splices it back; `propose_fixes` returns both plans; the engine attaches both to each HAUNTED finding. The design's fix block is split by requirement |
| dc50ae0 | 4.6 | `revenant fix FINDING_ID --direction code [--path PATH]`: a fresh scan, then the header, the notes and the diff, exit 0. An unknown ID, a finding that is not HAUNTED, a missing proposal or a scan error exits 2 with the reason on stderr (Requirements 12.1, 12.2, 12.5). The diff keeps a file's BOM |

## Design decisions

### Specs and steering

- The project is called Revenant (it was Living Specs). The package is `src/revenant/` and the CLI is `revenant scan` and `revenant fix`. Rejected: keeping the old name.
- product.md and tech.md are always included. structure.md applies to `src/**` and examples.md to `examples/**`. Rejected: putting the whole example into always-on steering.
- This file is always included, so each new session starts with the current state.
- Drift in `examples/candy_ledger/` is seeded on purpose. Never fix it unless asked (examples.md).
- Qualified tags use `/`: `candy-ledger/REQ-1.2`. Unqualified IDs resolve only when one spec defines them.
- Steering docs win over the spec when they conflict.
- UNTRACED is a count in the summary, not a status, and it never affects the exit code.
- A `# spec:` comment may sit above the first decorator; only decorator lines may come between it and the `def` or `class`.
- `revenant fix` has no separate apply command. `--apply` writes the change.
- Diffs are shown for HAUNTED findings only. DEAD and GHOST findings get a one-line hint.
- Requirement scope: the scan benchmark, spec-markdown rendering, a committed JSON Schema file and cross-OS identical output are in drift-detector-hardening, not in the core spec.
- Slice target dates: Slice 1 Nov 11, Slice 2 Nov 16, Slice 3 Nov 18, Slice 4 Nov 19, Slice 5 Nov 20. On Nov 15 the user asked for Slices 3 to 5 to be done that day, so those targets no longer apply.
- Python 3.11, not 3.12. `enum.StrEnum` needs 3.11, and the machine has Python 3.11.2 installed. Python 3.12's tokenize splits f-strings into several tokens, so tag reading must handle both forms.
- Build with hatchling. Runtime dependencies: pydantic 2.x and typer. Dev extra: pytest, hypothesis, fastapi. pytest runs with `--import-mode=importlib` and `filterwarnings=error`. The thorough Hypothesis profile (2,000 examples) is registered in `tests/conftest.py`.

### Spec tags and IDs

- Main form: `@implements("REQ-1.2")`, taking one or more IDs. Fallback: `# spec: REQ-1.2` above a `def` or `class`, or above its first decorator. It is also a tag at the end of a `def` or `class` line, including the first line of a multi-line signature (3.13).
- ID pattern `REQ-\d+(\.\d+)*` is compiled with `re.ASCII`, so non-ASCII digits are rejected. The qualified form is `spec/REQ-x`, with the spec name pattern `[a-z0-9]+(-[a-z0-9]+)*`.
- Requirement IDs come from the numbers written in requirements.md. The `<!-- id: -->` anchor idea was removed, because the written numbers already give stable IDs.
- A tag naming `REQ-N` covers `REQ-N` and every `REQ-N.M`, both for pairing and for tracing. `REQ-N.M` does not cover `REQ-N` when pairing, but it still traces `REQ-N`.
- Tag reading recognises `from revenant.runtime import implements [as x]`, `import *`, `import revenant.runtime [as x]` and `from revenant import runtime [as x]`. Not recognised: relative imports, `import revenant` followed by `revenant.runtime.implements(...)`, and a local function of the same name. Bare `@implements`, calls with no IDs, keyword arguments and non-literal arguments are `tag` errors. Repeated IDs are dropped, and the first occurrence is kept.
- Requirement-level tags on code: an element tagged `REQ-2` pairs with a lone declaration linked to `REQ-2.1`. An element tagged `REQ-2.1` does not pair with a declaration linked only to `REQ-2`.
- Comment tags (task 3.5). A `# spec:` comment is a tag when it names a `REQ-` ID and either stands alone on its line or sits at the end of a `def` or `class` line (3.13, task 3.10). It attaches to the definition in one of two places: directly above the `def` or `class` line (below any decorators), or directly above the first decorator, with only decorator lines between. A comment between two decorators does not attach (3.6, 3.7). A blank line, another comment or code breaks the link. Comment IDs are checked like decorator arguments, and a malformed one is a `tag` error at the comment's line. A comment that attaches to nothing is a warning when it names `REQ-`, even if malformed (Requirement 19, task 3.8). Otherwise it is ignored.
- `DecoratorTags` was renamed `DefinitionTags`, since a definition's tags now come from both forms. `definition_tags` merges them: IDs in source order, repeated IDs kept once at their first occurrence, all errors kept.
- `runtime.implements` is tagged by the `# spec:` comment written in task 1.3. The scanner has read that comment since task 3.5, so the root scan shows `implements` ALIVE.

### Parsing

- Encoding is UTF-8 only. A BOM is stripped and remembered, and CRLF, CR and LF are recorded. The text is normalised to LF and split on `\n` only, never with `splitlines()`, so line numbers match `ast`.
- Pre-filter: a Python file whose bytes lack `b"REQ-"` is skipped before decoding or parsing. Spec files are never pre-filtered.
- requirements.md never guesses. Malformed headings, bulleted criteria, and unclosed fences or comments are `spec_syntax` errors. Near misses such as `### Requirement One` or `## Requirement 1` are errors too. Duplicate numbers are errors, and the first occurrence is kept.
- design.md: `## Interfaces` runs to the next level-1 or level-2 heading. `Implements:` must be followed by a `python` fence. A name declared twice in one design is an error, which is stricter than the per-requirement rule.
- If requirements.md cannot be read, design.md is not parsed, because every `Implements:` ID would be reported as undefined.
- `parse_python` raises SyntaxError for NUL characters, with the line number, on every Python version.
- Annotations are canonicalised: `Optional[X]` becomes `X | None`, unions are flattened, the `typing.` prefix is removed, and List, Dict, Set, FrozenSet, Tuple and Type become builtins. Not equal: member order, duplicates, quoted forward references (`"Candy"` versus `Candy`) and other typing names such as Sequence.

### Scanning and extraction

- Only module-body definitions are elements: top-level functions and classes, and methods of top-level classes. Definitions nested in functions or classes, or inside module-level if, try or with blocks, are not elements.
- Tag errors are reported for every `implements` decorator in the file, including those outside the element scope.
- A method element carries only its own tags. Untagged methods of a tagged class still get elements with no references.
- Models: a direct `BaseModel` base makes a Pydantic model, and a `dataclass` decorator makes a dataclass. Fields are annotated class-body assignments, minus ClassVar, `_` names and `model_config`. Defaults follow the table in design.md.
- Model comparison: a required field's defaults are compared only for optional fields. A mutant on the required branch is equivalent on the extracted shapes.

### Pairing, comparison and findings

- Pairing runs per spec. A candidate has the same kind and a covering tag. Pass 1 pairs by name. Pass 2 pairs a leftover declaration with a leftover element only when each is the other's only candidate; otherwise both are DEAD. Methods pair through their paired class. A method element is the first `Class.method` below the class line in the same file.
- Output follows declaration order, and input order does not change results (property-tested).
- Signatures compare positionally, then the function name and return annotation. `is_async`, decorators, bodies and docstrings are not compared.
- Models compare fields by name, ignoring field order. Model kind (Pydantic or dataclass) is not compared in v1.
- Severity: high for names, missing, extra, renamed, reordered or kind-changed parameters, and for required status; medium for annotations; low for defaults and default factories. The highest severity of a finding wins.
- Finding ID: `<spec>/<lowest requirement>/<qualified name>`. GHOST ID: `ghost/<file>/<qualified name>/<reference>`. IDs never contain line numbers.
- Findings sort by spec, requirement number (numeric), subject, file, line, then ID.
- If any error exists, the engine returns errors only, with no findings and no fix plans (13.8). A partial result could turn every tag that points at a broken spec into a GHOST.
- DEAD (task 3.3): one finding per declaration with no paired code. A declared method is reported only when its class has code, so a DEAD class gives one finding, not one per method (8.2). The hint names the declaration and a qualified tag built from the declaration's lowest requirement ID, because the lowest ID is the one the user should tag.
- Requirements without declarations (task 3.3): a requirement is traced when a tag names it or one of its criteria. A traced requirement gets an ALIVE finding with ID `<spec>/REQ-N`, subject `REQ-N`, the requirement heading as its spec location, and the first tagging element in file and line order as its code location. Rejected: no code location, because requirement 10.1 requires both locations. An untraced requirement gets no finding; it is listed as `<spec>/REQ-N` in numeric order (8.3, 8.4).
- The summary counts ALIVE findings from paired declarations and from traced requirements together.
- GHOST (task 3.4), in `drift/linking.py` as the design's module table says: one finding per reference that no spec defines, located at the line of its tag, so the code location is the tag rather than the definition. The ID is `ghost/<file>/<element>/<reference as written>`, which holds no line number. `spec` keeps the spec the tag named, if any. The hint has three forms: an unknown plain ID, an unknown spec name, and a known spec that lacks the ID. Ambiguous plain references are not GHOSTs; they are errors.

### Reports and CLI

- Markdown: a summary table (ALIVE, HAUNTED, DEAD, GHOST), then UNTRACED with its IDs, an Errors section when errors exist, sections per spec and requirement, and a final `## Ghosts` section. Diff fences are longer than any backtick run inside them, and table cells escape pipes.
- Warnings (decided by the user): unattached `# spec:` comments are warnings in a Markdown Warnings section and in a JSON `warnings` list. A warning never changes the findings or the exit code. The DEAD hint names a warned comment when the definition after it has the DEAD name. Reason: a misplaced tag used to fail silently. Both messages are the ones Requirement 19.2 gives.
- Task 3.8 (implemented): `unattached_comment_warnings` warns for each standalone `# spec:` comment that names `REQ-`, even a malformed one, when no definition attaches to it. `definition` is the element name of the definition after the comment (`Class.method` for a method). It is none for a nested definition and when no definition follows. The DEAD sentence names the first warning in (file, line) order. Warnings come back with the errors when errors exist. `attached_comment_line` in tags.py is the one attachment rule for tags and warnings, so the two cannot disagree.
- Trailing `# spec:` comments (decided Nov 15). A comment at the end of the `def` or `class` line, including the first line of a multi-line signature, is a tag of that definition (3.13). A comment at the end of any other code line is not a tag. It gets the warning of Requirement 19.6, which puts the file and line in front of the sentence the user gave: "Spec comment at the end of a code line is not a tag. Put it on the def/class line or on its own line above the definition." The warning needs `REQ-` in the comment, as 19.1 does, and names no definition, so it never adds to a DEAD hint. Implemented in task 3.10, see the next bullet.
- Task 3.10 (implemented): `read_comment_tags` returns the standalone and the trailing `# spec:` comments, with a `trailing` flag. `definition_tags` merges the trailing comment on a `def` or `class` line (3.13), and `attached_comment_line` never attaches a trailing comment. The column is read from the physical line, not from `token.line`, so a comment after a multi-line string is read on its own line. `unattached_comment_warnings` reports each other trailing comment that names `REQ-`, with kind `trailing_comment`, the message of Requirement 19.6, and no definition name, so no DEAD hint changes. The design gained REQ-3.13 and REQ-3.14 on `read_comment_tags`, which the plan had not listed, because the function now reads both kinds. One existing test changed: a comment after code on a non-def line is still not a tag, but it is now read as trailing.
- Task 3.11 (implemented): `add_candy` carries `# spec: candy-ledger/REQ-1.1` above its route decorator, which is the first decorator, so it attaches. `list_candies` carries `# spec: candy-ledger/REQ-2.1` directly above its `def`, below its route decorator. The other three endpoints keep `@implements`. The second placement is the ordinary one the spec describes, so the example shows only documented forms; the trailing def-line form is covered by tests, not by the example. The main scan stays ALIVE only, with UNTRACED 0 and exit 0 (17.3).
- Task 3.12 (demo, no code change): the example has no requirement without interfaces, so the UNTRACED step adds Requirement 5 to the temporary copy only, traced by a tag on `_require`. The copy then has one HAUNTED change (`CandyItem.kind` from `str` to `int`), one DEAD (`eat_candy` deleted), one GHOST (`_require` tagged with the mistyped `candy-ledger/REQ-22`), and UNTRACED 1 once the tag for Requirement 5 is removed. The warning check separates the comment of `get_candy` from its def. `get_candy` keeps its decorator tag, so the exit code stays 0, as the demo requires. A comment above a def that carries no other tag would orphan its declaration and change the exit code.
- Wording (decided by the user): "Became optional" and "Became required" replace "Required status changed". A return annotation's sentence names no function, because its difference's subject is `return`.
- Task 3.6 (implemented): `report/wording.py` holds the one sentence per kind. The Markdown report lists sentences as bullets in place of the difference table, and `_cell` is gone. The CLI writes the Markdown as UTF-8 bytes to standard output, because a redirected Windows run could not encode the arrow with the locale code page. A subprocess test with stdout redirected to a file covers it.
- Plain-language sentences come from `report/wording.py`, one per difference kind (the table is in design.md). Names are in backticks, values are plain text, a missing value is `none`, and a declared value and a code value are joined with an arrow.
- JSON keeps the raw `kind` and adds `message` right after it. The renderer adds `message`, not the model, so `models.py` does not import `report/wording.py` and no import cycle forms.
- Task 3.9 (implemented): `render_json` dumps the report model's data in field order, with two-space indentation, `ensure_ascii` off and a final newline, so the output is UTF-8 with LF endings. Each difference gets its message right after its kind. The renderer adds the message, not the model, so `models.py` does not import the wording module. `--format` takes `md` or `json`; any other value is a usage error. `--show-alive` changes nothing in the JSON, which always lists every finding.
- Markdown hides ALIVE findings by default. When any are hidden, the report ends with `N ALIVE (hidden; use --show-alive)`. `--show-alive` lists them. The summary table always shows every count.
- Output is written as UTF-8 bytes whatever the console code page. Some Windows code pages cannot encode the arrow, so a redirected run could otherwise crash.
- Exit codes: 0 when no finding has a failing status; 1 when one does (HAUNTED, DEAD and GHOST by default, or the `--fail-on` list); 2 for a tool error, including an unparseable spec.
- `--fail-on` is case-insensitive. Unknown or empty values are usage errors (exit 2). Errors go to stderr and into the Markdown report. A scan never writes files.
- `fix` gets a `--path` option, which the design adds, so tests and the demo can target `examples/candy_ledger` from the repository root.

### Fixes (Slices 3 and 4)

- Rendering (task 4.1): `render_signature` and `render_class` are the design's two functions. A signature wraps when its line, with the indent, is longer than 88 characters: one parameter per line with a trailing comma. `render_field` is public and untagged, because the code fix writes field lines with it (task 4.4). The renderer adds no imports, so a rendered `Field(...)`, `field(...)` or annotation can name something the module does not import. Task 4.4 must note that case rather than add an import, because Requirement 11.2 limits code fixes to signature and field lines.
- Source patching (task 4.2): the signature span runs from `def` to the colon at bracket depth 0, found with `tokenize`. An `async` before `def` stays, and a colon inside brackets does not end the span. Comments inside the old signature move to the end of the new first line. Reason: a `# spec:` tag on the first line of a multi-line signature would otherwise disappear, and the rescanned finding would turn DEAD or GHOST, which 11.5 forbids. A replacement must be one `def` header, and it is compiled as well as parsed, because `ast.parse` accepts a repeated parameter name that only the compiler rejects. The caller writes the indentation of continuation lines; the function does not reindent them.
- Field lines (task 4.2): `replace_lines` takes 1-based inclusive line numbers, with `last = first - 1` for an insertion and no lines for a deletion. `statement_range` gives a statement's first and last line, decorators included. `statements_own_their_lines` refuses a class body whose statements share a line, so a field patch never rewrites a neighbouring statement (task 4.4 uses it).
- `content_sha256` hashes the UTF-8 bytes of the LF-normalised text, so a line-ending change alone does not change `FixPlan.base_sha256`. The patch is computed on that text, so the hash should cover that text.
- Diffs (task 4.3): `unified_diff` runs `difflib` on lines that keep their newline, then adds `\ No newline at end of file` after a line that lacks one, because `difflib` does not add it and git needs it. A path must be relative and use forward slashes, so a Windows path cannot produce a header that `git apply` rejects. The git property test runs 30 examples in every profile, because each example starts git twice; the thorough profile does not raise it.
- Code proposals (task 4.4): `code_fix_plan(finding, pairing, code_source)` builds the `code` plan. It rewrites a function's signature, or a class's name and field lines, then parses the patched file, finds the same definition by its position (top-level index, then method index inside its class), and requires `compare_shapes` to find no difference. The check runs on the code's own AST, so a plan is never offered unless its extraction matches the declaration. The function is untagged until task 5.1 gives `propose_fixes` both plans.
- Two refusals that are not the same. `FixError` means the rewritten text failed its check (invalid Python, or a different extraction). That is a Revenant bug, and the engine reports it as an internal error (exit 2). `FixUnavailable` means the layout is one that a code proposal does not rewrite. Nothing failed, so the finding gets a hint and no proposal. A plain class whose declaration has fields is one such layout: making it a model would add a base class or a decorator, which Requirement 11.2 does not allow. Reason: an internal error there would make the whole scan exit 2 for a legitimate HAUNTED finding.
- Class headers: only the class name changes, because Requirement 11.3 names classes. Bases and decorators are never written. A class name that the rename cannot find on its `class` line is also `FixUnavailable`.
- Fields: extra fields are deleted. A changed field is replaced by `render_field` in the code's model kind, and its trailing comments are kept. A missing field goes after the last code field, else after the docstring, else before the first statement. If every statement of a class body is an extra field, the last deletion becomes `pass`, so the class stays valid (a property test found this).
- Notes: the Requirement 11.3 rename note for a function, method or class rename, a parameter rename, and a removed parameter. The module also gets one note for each name the new code uses without defining or importing it (builtins excepted), such as `Field` when the file does not import it. That goes beyond 11.3, because the fix would otherwise break the import without warning.
- Model kind: the code's own kind (Pydantic or dataclass) is kept, because the kind is not compared in v1.
- `revenant fix` with both directions (task 5.3): `--direction` accepts `code` or `spec`. Without `--apply` the command prints the proposal as before. With `--apply`, it runs `apply_fix_plan` on the fresh scan's plan and prints the changed file's path relative to the project. Errors from applying exit 2 with the reason on stderr. Reason: the printed path is what a script needs to check which file changed.
- Markdown fix commands (housekeeping, after 6.5): each non-ALIVE finding shows its ID. A HAUNTED finding with proposals also shows `revenant fix <id> --direction code --apply` and the spec form. `--path` is added when the scan was given a folder other than `.`, and a folder name with spaces is quoted. A HAUNTED finding without proposals shows no commands, because they would exit 2, and its hint explains why. `render_markdown` gains `project_path`, which the scan command passes.
- Applying (task 5.2): `apply_fix_plan` reads the file as UTF-8, checks that its normalised text still hashes to the plan's base hash, restores the BOM and the file's newline style, and writes a temporary file beside the target that `os.replace` swaps in. A file with mixed LF and CRLF lines, or with CR-only lines, is refused, because one newline style would change lines the fix does not touch. A failed replacement removes the temporary file, so the target is left as it was. Reason: the line-ending rule must not reformat a file silently.
- Spec proposals (task 5.1): `spec_fix_plan` finds the declaration's block in design.md (its `block_first_line` to `block_last_line`), dedents it by the fence's indentation, and patches only that text with the same rewrite as the code side, with the roles swapped: the code's shape is the target and the declaration is the text. It re-parses the block and compares the extraction with the code's shape. Then it splices the block back with `replace_lines`, so the text around the block does not change. A rename changes the declared name, so the finding ID changes, as Requirement 11.5 allows. Spec proposals carry no notes, because Requirement 11.3 covers code proposals only.
- `propose_fixes` (tagged REQ-11.1 and REQ-11.2) returns the code plan, then the spec plan. The design block is split into three, so that each function cites only its own IDs: `FixPlan` (all four), `propose_fixes` (11.1, 11.2) and `apply_fix_plan` (12.3, 12.4). The engine uses it, and it reads the spec file again with `read_spec_file`, once per scan.
- Attaching code proposals (task 4.5): the engine keeps each code file's `SourceFile`, and passes each HAUNTED finding's pairing to `code_fix_plan`. The proposal goes into `Finding.fixes`, and the plan into `ScanResult.fix_plans`. ALIVE, DEAD and GHOST findings get no proposal (11.7). A layout that gets `FixUnavailable` keeps its HAUNTED finding, and the finding gets the hint `No code proposal: ...`, so the report says why no diff is shown. This is the one HAUNTED case with a hint. A `FixError` makes the scan return errors only, with an `internal` error at the element's line, and exit 2, as the design requires for a failed check. Reason: a HAUNTED finding is the only status with a diff, and a missing diff should not look like a silent gap.
- `revenant fix` (task 4.6): `--direction` is required. `code` scans afresh and prints a header, the notes and the diff, as UTF-8 bytes, then exits 0. `spec` exits 2 until task 5.3. Unknown IDs, findings that are not HAUNTED, missing proposals and scan errors exit 2 with the reason on stderr, and nothing is written. Reason: `git apply` reads a diff that has text before its first `---` line (checked), so the header and notes can stay in the output that a user pipes.
- Demo (task 4.7): the copy's `eat_candy` default changed from 1 to 2. The printed fix is applied with `git -c core.autocrlf=false apply`, and the patched file is then byte-identical to the example. On this machine the system Git config sets `core.autocrlf=true`, so a plain `git apply` writes the LF result as CRLF. That conversion is Git's, not Revenant's. The `--apply` path (task 5.2) writes the file's own bytes and does not go through Git.
- Mutation run (Slice 3): 12 faults in `code_scanner/rendering.py`, `fixes/source_patching.py`, `fixes/unified_diff.py` and `fixes/proposals.py` (wrap threshold, `async`, bare `*`, colon depth, comment move, line range, statement boundary, no-newline marker, context, rename note, changed fields, BOM). All 12 were caught, the unmodified copy passed, and no search string was skipped.
- Diff bytes (found while testing task 4.6): `git apply` accepts LF diff lines against a CRLF file and keeps the file's CRLF endings (checked on Windows), so the diff stays LF. A BOM is not in the proposal text, so it goes back in front of both texts, so that a hunk on line 1 matches the file.

### Save hook (task 2)

- `.kiro/hooks/revenant-scan-on-save.json` was created with the `createHook` tool. It runs on PostFileSave for `.py` files and for spec markdown. Its command prints the summary table, the UNTRACED line and any error lines, and always exits 0. A non-zero exit would be a silent failure in Kiro and would hide the summary.
- Its trigger is not verified yet. It activates at the next session start.

### spec-graveyard page (tasks 1.1 to 2.1)

- The page data is one compact JSON object, with `<`, `>`, `&`, U+2028 and U+2029 written as escapes. The assets are read with `importlib.resources`, and the builder replaces each placeholder once. Reason: the test for outside references scans the whole rendered page, so the assets may hold no `http`, `//`, `url(`, `src=` or `href=`, comments included.
- SVG art is set with `innerHTML` from fixed strings, with no `xmlns` attribute. Reason: that attribute holds the literal `http` string, which the outside-reference test rejects. Finding text goes through `textContent`, so a subject cannot inject markup.
- `messages` comes from `describe_difference`, the same function the Markdown report uses (task 1.2).
- The ghost offset is FNV-1a over the UTF-8 bytes of the finding ID, modulo 1000, divided by 1000, computed in the script and set as `--wander-offset`. The CSS starts the 24 s wander at `offset * -24s`. The browser test checks the published FNV-1a vector for `a` (0.22).
- Flicker periods are 2 s, 1 s and 0.5 s for low, medium and high severity, with the opacity dipping to 0.85, 0.70 and 0.50. Only HAUNTED ghosts flicker. Reason: 2 flickers per second is the fastest the requirements allow, so no period is shorter than 0.5 s.
- Superseded by the redesign: the left-edge ghost column is gone. GHOST findings are wisps in the Outside the fence column (requirements 1.5 and 17).
- Playwright is in the `dev` extra, and tech.md has its justification line. Task 4.1 still adds the `graveyard` extra. The browser tests were added in 2.1 because they need Playwright now. Reason: the task 4.1 check says the extras must list exactly their packages, and 2.1 needs `playwright` installed to run.
- Browser tests use the installed Edge (`channel="msedge"`) and carry the `browser` marker, which is registered in pyproject.toml. Reason: `filterwarnings = error` turns an unregistered marker into a failure.
- Edge 157 headless ran the tests on this machine. Playwright 1.65.2 is installed in `.venv`.

### Finding kind and requirement titles (drift-detector-core Requirements 20 and 21)

- The kind comes from the shape and the qualified name only (`drift/kinds.py`). A function is `function` or `method` (dot in the name), a class with `data_model` is `model`, and any other class is `class`. Reason: capitalisation does not tell a class from a model. The rule lives in its own module, because `linking.py` builds GHOST findings and `findings.py` imports `linking`, so a function in `findings.py` would make an import cycle.
- `kind` is a required field. Every `Finding` must say its kind. Reason: a default would hide a missing kind.
- `requirement_titles` is a dict in the report, keyed `spec/REQ-N`, sorted by key. Untitled requirements are left out, and an errors-only report is empty. Reason: the graveyard signs need the titles, and sorted keys keep the JSON identical across runs (Requirement 15.1).
- `Report` is not hashable, because it holds a dict. The round-trip test skips the hash check for `Report` only. Reason: equality is the property that matters for a report.
- Design blocks were split so that each block cites only its own requirements: `Finding` (with REQ-20.3), `Report` (with REQ-21.1) and the errors and summary block. Reason: the conformance test compares each class with the `Implements:` line of its block.
- Known limit: a requirement with no title in requirements.md has no entry, so its sign shows the ID only.

### Spec-graveyard redesign (tasks 2.1 to 2.9)

- The reference prototype is the visual reference, kept in `.kiro/specs/spec-graveyard/reference/`. Its differences from the spec are listed in requirements.md, Decisions: a choice in place of side-by-side diffs, selects kept, "Hide alive" wording, no `url(`, copy buttons in the static form, live Resurrect.
- The stone shape comes from a `kind` field on findings (drift-detector-core Requirement 20). The reason is that capitalisation does not tell a function from a class or a model.
- Requirement titles come from the report (`requirement_titles`, keyed `spec/REQ-N`). The reason is that the page must not read requirements.md.
- GHOST findings sit in an "Outside the fence" column, which replaces the edge wander of the first version.
- Requirement IDs are unchanged, and new requirements are numbered after 16, so no existing tag needs a change.
- Implementation: the page's own script is the only logic. The rules are: the static form never shows an apply button (the drawer copies text); live Resurrect posts to `/api/fix` and then re-renders the whole plot list from the returned report, with a 0.8 s lift on the new ALIVE stone. The reason for a full re-render is that the response carries the whole report, and that keeps the two forms on one render path.
- The live response must carry `messages` as well as `report`, so the drawer can show "What drifted" after a fix. Task 3.3 says so.
- Headline and tally counts findings, not specs, so that they match each other.
- Contrast: names and status words use mist (`#9097ad`) on the page background. Mist is 4.78:1 on the lightest part of the horizon gradient (`#232b48`). A test walks the background of each text element and checks it.
- Names have no `<wbr>` except after an underscore, so a long word with no underscore can run past the 104 px name column. That is a known limit: the name overflows and does not break mid-word.
- Browser tests use one sample in `tests/graveyard/conftest.py`, so each module reads the same findings. The live test stubs `/api/fix` with Playwright routes on `http://127.0.0.1:8666/`. No server runs, and the token and body are checked in the stubbed request.
- The reference's `url(#stoneFill)` is replaced by a plain colour, so the page keeps no `url(` value (the outside-reference test rejects it).

### Live server and contracts (Nov 17)

- **Report cache keyed by the layout stamp.** `/api/report` rescans only when the stamp changes (Requirement 11.4); a fix clears the cache. A lock serialises fixes.
- **409 refreshes the data, not the page.** The page fetches the current report and says the files changed, so the reader keeps their filters and position.
- **Resurrection in two beats, 0.8 s in all.** The ectoplasm lifts away from the HAUNTED stone (0.3 s), then the rescanned stone settles ALIVE (0.5 s). This restores the reference prototype's lift-off, which the port had lost.
- **Browser channel switch.** `REVENANT_BROWSER_CHANNEL=chromium` runs the browser tests in Playwright's Chromium (for CI and machines without Edge). The default stays `msedge` (Requirement 14.5).
- **Contract models live in drift-detector-core (Requirement 22).** `models.py` mirrors that spec's design exactly, so `ContractKind`, `ContractTag` and `EnforcedCriterion` are declared there. The `contracts` spec owns the runtime, the scanner rule and the graveyard.
- **`ContractViolation` subclasses `AssertionError`.** A broken contract is a bug, not a validation error, so it is not confused with FastAPI's 422.
- **The criterion text is never copied into code.** It is read from the nearest `.kiro/specs` only when a contract fails; copying it would create drift.
- **Stacked contracts.** `functools.wraps` carries `__revenant_contracts__` outward, so the outermost function lists every contract.

### Process rules

- Commit one task per commit, with subject `Task X.Y: ...` and body bullets. Author is Vishwa <vn2065@nyu.edu> from the global git config. No co-author or AI lines. Never change git config. Branch is `main`.
- Mutation checks run once per slice, not once per task, and only for tasks that change `spec_parser/`, `code_scanner/`, `drift/` or `fixes/`. Each slice closes with one run over its changes in those folders. Other tasks get unit and property tests and their CLI check. Decided Nov 15.
- Commit message correction: the 5.2 commit (4dd2e2e) says its body adds the design.md split of the `apply_fix_plan` block. The split actually landed in task 5.1 (ee35503), which is where the design file changed. The 5.2 message cannot be changed without rewriting history, so this note is the correct record.
- Keep dependencies minimal. Each new dependency gets a one-line justification in tech.md in the same change.
- Change a design declaration in the same commit as its code. The design conformance tests compare each tagged function's signature and tags with its `Implements:` line.
- Put one `Implements:` line in each Interfaces block, and split blocks so that each function cites only its own requirements.
- A test fixture containing `REQ-` must not be a top-level tagged definition in a test module, because the scanner reads test files.
- Recursive Hypothesis strategies go straight into `@given`. Drawing them through `st.data()` or `@st.composite` makes pytest hang after the tests finish on this machine (Hypothesis 6.170).

### MCP server (mcp-server spec)

- **The `mcp` library is pinned to 1.x** (`mcp>=1.30,<2`), in the `mcp` extra and in `dev`. Reason: `mcp` 2.x renamed `FastMCP` to `MCPServer` and changed other APIs, and the SDK advises `mcp<2` for v1 code.
- **`revenant_fix` takes `path`** (default `.`), which the request did not list. Reason: without it a fix would act on the server's working directory, not on a project the agent named. It mirrors `revenant fix --path`.
- **Tool results are JSON text.** `revenant_scan` returns the bytes of `render_json`. `revenant_fix` returns an object with the finding ID, direction, `applied`, target file, notes and diff.
- **A scan error stays in the report.** A fix that is refused, or cannot be written, fails the call with its reason.
- **Writing is opt-in twice.** `apply` defaults to false, and `.kiro/settings/mcp.json` auto-approves only `revenant_scan`.
- **`engine.fix_finding` is the one fix path.** `revenant fix` calls it. `FixRefused.errors` carries the scan errors, so the command prints what it printed before.
- **Standard output carries only protocol messages.** The stdio round-trip test fails if anything else reaches it.
- **Config uses the relative path `.venv\Scripts\revenant.exe`.** Kiro starts the server from the project folder, so the committed file works on any clone set up with the documented venv. Checked: after the change Kiro restarted the server as `.venv\Scripts\revenant.exe mcp`, and `revenant_scan` answered from chat. The absolute path was used before that check.

## spec-graveyard decisions (answers recorded in its requirements.md)

- Task 1.1: `render_static_page`'s design block now cites only the IDs that task 1.1 implements (8.2, 8.3, 12.1, 12.3). The design put 8.1, 8.4 and 13.1 on the same block, but the CLI command (task 1.3) and the detail panel (task 2.4) carry them, so their declarations are added with those tasks. Reason: a tag must match its design block, and tagging the page with IDs it does not implement would claim work that is not done.
- Task 1.1: the page embeds the report with `<`, `>`, `&`, U+2028 and U+2029 escaped. The assets are read with `importlib.resources`, and the template replaces each of its three placeholders exactly once, in one pass, so inserted text is never scanned again.
- Task 1.3: `--format html` is the third format. The format error now reads "choose md, json or html". The scan command's own behaviour is tested in tests/test_cli.py, and it has no design declaration, so it carries no tag. The static page is built only when asked, so the default `md` path is unchanged.
- Task 1.1: the JavaScript and CSS are skeletons. They carry their requirements in comments at the top, and they avoid `//` and any outside reference, which the static-page test checks.

- Fix requests need the token, an Own-origin Origin header (when present) and a Host header of 127.0.0.1 or localhost with the server's port. The Host check was added by us against DNS rebinding. Reason: a page in another tab can send cross-origin POSTs without reading the token.
- A fix is refused (409) when the content version differs from the version the page shows. The version is a SHA-256 of file contents, so the check does not depend on modification times.
- Polling uses file names and modification times (cheap); the fix check uses content hashes (exact). The page stops polling while its tab is hidden.
- The static report is built from the `haunted` branch, and CI checks that `docs/index.html` matches it. GitHub Pages serves `main` → `/docs` at https://vn2065.github.io/revenant/.
- Flicker is 0.5, 1 and 2 per second, with opacity dips of 15%, 30% and 50%, eased. Nothing flashes more than three times a second (WCAG 2.3.1).
- Playwright uses the installed Edge locally (`channel="msedge"`) and downloads Chromium only in CI. Browser support: latest Chrome, Edge and Firefox; Safari best-effort.

## Known limits (v1)

- A class that inherits its fields from a model defined elsewhere is not recognised as a model.
- Model kind (Pydantic or dataclass) is not compared.
- A quoted forward reference (`"Candy"`) is not equal to `Candy`.
- Only module-body definitions are scanned as elements.
- `import revenant` followed by `revenant.runtime.implements(...)`, and relative imports, are not tags.
- Type parameters (`def f[T]`) are not part of a signature.
- A `# spec:` comment that names `REQ-` but attaches to no definition is a warning (Requirement 19), not a tag. A `# spec:` comment at the end of a code line other than a `def` or `class` line is not a tag. It gets the warning of Requirement 19.6.
- A definition outside the module body (nested in a function or class, or inside an `if`, `try` or `with` block) is not an element, so its tags have no effect. A `# spec:` comment on or above such a definition still attaches to it, so it gets no warning. Kept as a documented limit (decided Nov 15).
- Two GHOST findings for the same reference on two same-named elements in one file share an ID, because the ID has no line number. Duplicate names in one module are rare.
- A plain class whose declaration has fields gets no code proposal, because a proposal would have to add a base class or a decorator (Requirement 11.2). The finding's hint says so. The `spec` proposal (task 5.1) is the way to fix it.
- A class whose body shares a line with its header gets no code proposal when its fields must change.
- A finding gets both proposals or neither. When one side has no proposal (a plain class in the code against a model in the design, or the reverse for fields), `propose_fixes` raises `FixUnavailable`, the finding gets the hint, and the other side is withheld too. The hint names the side that is missing, such as `No spec proposal: ...`.

## Example project (examples/candy_ledger)

- A nested project with its own `.kiro/specs/candy-ledger/`. Root scans skip nested projects.
- A FastAPI app with five endpoints (`add_candy`, `list_candies`, `get_candy`, `eat_candy` with default `amount: int = 1`, `stock_summary`) and two models (`CandyItem`, `StockSummary`).
- Requirement 5 of candy_ledger (housekeeping) has no interface. A `# spec:` comment above `eat_candy` traces it, so it is ALIVE and not UNTRACED. This shows the comment-tag form on a requirement that has no design entry (Requirement 17.2).
- The main branch has no seeded drift. The `haunted` branch was created from main in task 6.2 and is rebased onto main after each main commit, and it differs from main only in `examples/candy_ledger/`.

## Process notes for this machine

- The `.venv` lacked `uvicorn`, so two graveyard test modules failed at collection. `pip install -e ".[dev]"` restored the documented setup. Check this first if collection fails with `No module named 'uvicorn'`.

- Windows PowerShell 5.1 `Set-Content -Encoding UTF8` writes a byte-order mark. That broke `pyproject.toml` (TOML rejects the mark) and added marks to several Markdown files. Edit files with the edit tool, or write without a mark (`[IO.File]::WriteAllBytes`). Check the first bytes after any scripted rewrite.

- Windows and PowerShell. The venv Python is `.\.venv\Scripts\python.exe`, and the CLI is `.\.venv\Scripts\revenant.exe`.
- Multi-line here-strings in `execute_pwsh` did not run reliably. Write temporary files with the file tool under `%TEMP%`, or pass commit message paragraphs as separate `-m` arguments.
- Long foreground commands can be interrupted. For pytest, start the process with `Start-Process`, redirect its output to `$env:TEMP\revenant_pytest_out.txt`, wait for it to exit, then read that file.
- After an interruption, check `git log` before running a commit again.
- The full suite takes about 30 seconds. The thorough Hypothesis profile is run with `--hypothesis-profile=thorough`.
- Mutation scripts are in `%TEMP%\revenant_mutation_*.py`. Delete the `revenant_*` files in `%TEMP%` when the work they belong to is done.
- Mutation harness pattern (`revenant_mutation_33.py`): copy `src`, `tests`, `.kiro` and `examples` to a work folder, run the baseline first (it must pass), then apply one exact text replacement per mutant and run the targeted tests with `PYTHONPATH` set to the work folder's `src`. Check that each search string matches exactly once. Run it in the background and read the results file.
- Short foreground commands can still be interrupted (`venant> ^C`). Background processes that write to files work. `ExitCode` from `Start-Process` reads back empty, so exit codes are checked through CliRunner tests.
- PowerShell's `>` redirection re-encodes a native program's output, so a file written that way does not hold the CLI's UTF-8 bytes (the arrow came out as mojibake). To check the bytes of a report on Windows, write it with `cmd /c "... > file"`, which passes the bytes through unchanged. The subprocess tests in `tests/test_cli.py` already do this.
- The log row for a task shows `pending` until the next commit fills in its hash.
- Test modules write `# spec:` only inside strings. A real comment in a test module is a tag, and the repository scan would read it.
- Piping `git archive` into `tar` corrupts the archive on this machine. Write it with `git archive --format=tar --output=<file> HEAD`, then extract it with `tar -xf <file> -C <folder>`.
- To test a commit's exact state while other work is uncommitted, extract HEAD into a folder under `$env:TEMP`, copy in the task's files, and run pytest there with `PYTHONPATH` set to that folder's `src`. Check `revenant.__file__` first.

## Next

1. Rebase `haunted` onto main after each main commit; `git diff --stat main haunted` must list only the two seeded files. Since the repository is public, push it with `git push --force-with-lease origin haunted`.
2. Verify the save hook: open a new session, save a `.py` file, and check that the summary shows. If not, switch the hook to an agent action.
3. spec-graveyard delivery (4.1 to 4.5): CI workflow (use `REVENANT_BROWSER_CHANNEL=chromium`), `docs/` from haunted, README, browser matrix, demo checkpoint.
4. Write-up and video (see the director's script). The Kiro Crew App stays deferred unless time remains.

## Open questions

- Save hook: whether the trigger fires (Next, item 3).
- candy_ledger has no requirement without interfaces, so the 3.12 demo adds one in its temporary copy. Should the example itself get one? That would need a tag on main and a new expected finding count on the haunted branch (task 6.3).



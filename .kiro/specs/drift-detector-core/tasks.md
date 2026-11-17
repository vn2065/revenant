# Implementation Plan

The plan is organised as vertical slices. Each slice ships its own tests, including the property tests that slice needs, and ends with a CLI run you can demo. Task 2 adds a save hook right after Slice 1, and the hook then runs on this repo for every later slice.

Target dates (2026): Slice 1 by Nov 11, Slice 2 by Nov 16, Slice 3 by Nov 18, Slice 4 by Nov 19, Slice 5 by Nov 20. The save hook (task 2) has no date of its own; it comes straight after Slice 1.

Working rules for every task:

- Test thoroughly before finishing the task, as described in the Testing section of `tech.md`: tests for every listed criterion, edge cases and error paths, the whole suite passing with warnings as errors, and the task's demo or CLI check.
- Mutation checks run once per slice, not once per task. Only tasks that change `spec_parser/`, `code_scanner/`, `drift/` or `fixes/` count. Each slice closes with one mutation run over its changes in those folders. Tasks that touch only `report/`, `cli.py` or the examples get unit and property tests and their CLI check.
- Commit when the task is done, as described in the Git section of `tech.md`: one commit per task, with a message naming the task and what it did, and no co-author or AI trailers.
- Tag new code in `src/revenant/` with qualified IDs, for example `@implements("drift-detector-core/REQ-6.1")`. Qualified IDs are required because `drift-detector-hardening` also defines `REQ-1` to `REQ-4`. Each tagged declaration then moves from DEAD to ALIVE in the save hook's summary.
- Never touch the seeded drift on the `haunted` branch (see `examples.md`).
- After each task, update the progress and decisions file `.kiro/steering/progress-and-decisions.md`: the task log with its commit, each design decision with its reason, and any limit found.
- Change a design declaration in the same commit as its code. The design conformance tests compare each tagged function's signature and tags with its `Implements:` line, so a declaration that changes ahead of its code fails the suite. The `render_markdown` declaration therefore changes in task 3.6 (REQ-18.3) and task 3.7 (`show_alive`, REQ-14.6 to 14.8).
- Keep tagged test fixtures out of reach of a scan of this repository: put them in source strings, temporary files, or inside test functions, never as top-level tagged definitions in a test module. Test files contain `REQ-`, so they pass the pre-filter and are scanned.

- [ ] 1. Slice 1 (target: Nov 11): parse specs, read `@implements` tags, detect signature drift, report in Markdown

- [x] 1.1 Set up the project
  - Use the installed Python 3.11 (`py -3.11`). No new Python install is needed.
  - Create `pyproject.toml`: `requires-python = ">=3.11"`, the `hatchling` build backend, runtime dependencies `pydantic` (v2) and `typer`, a `dev` extra with `pytest`, `hypothesis` and `fastapi`, and a `revenant` console script pointing at `revenant.cli:app`.
  - Add `hatchling` to the dependency list in `tech.md` with a one-line justification.
  - Create `src/revenant/__init__.py` with `__version__`, `src/revenant/__main__.py` so `python -m revenant` works, the empty packages from `structure.md`, `tests/`, and a `.gitignore` for `.venv/`, `__pycache__/`, `.pytest_cache/`, `.hypothesis/` and `*.egg-info/`.
  - Create `.venv` with `py -3.11 -m venv .venv` and install the project in editable mode with the `dev` extra.
  - Demo: `revenant --help` lists `scan` and `fix`, and `pytest` runs.
  - _Requirements: 13.1_

- [x] 1.2 Create the shared models
  - Write `models.py` with every model and enum in the design's Interfaces section: `frozen=True`, tuples, and field order exactly as declared.
  - Tests in `tests/test_models.py`: models are immutable, round-trip through `model_dump_json` and `model_validate_json`, and enum values serialise as the status words.
  - _Requirements: 10.1, 14.2, 14.5_

- [x] 1.3 Write the runtime module
  - `runtime.py`: `implements(*requirement_ids)` validates each ID against the qualified pattern (compiled with `re.ASCII`), stores the IDs on the object as `__revenant_requirements__`, and returns the same object.
  - Tag the classes in `models.py` with `@implements`, using the IDs of their `Implements:` lines in the design. Task 1.2 could not tag them, because `implements` is written in this task.
  - Tests in `tests/test_runtime.py`: it returns the same object for functions and classes; it raises `ValueError` for no IDs and for malformed IDs, including a non-ASCII digit; and a subprocess that imports `revenant.runtime` loads no `pydantic` or `typer`.
  - _Requirements: 3.1, 3.2, 3.3, 3.4_

- [x] 1.4 Find and read project files
  - `project.py`: discover specs and `.py` files with the exclusions and nested-project rule; read files with LF normalisation and remember CRLF and BOM; apply the `b"REQ-"` pre-filter before decoding.
  - Tests in `tests/test_project.py`: excluded and nested folders are skipped; results are sorted; CRLF and BOM are recorded; a file without `REQ-` returns `None` even when it is broken or not valid UTF-8; a non-UTF-8 file with `REQ-` gives an `encoding` error; a missing `.kiro/specs/` gives a `discovery` error.
  - _Requirements: 1.1, 1.6, 4.1, 4.2, 4.7, 15.1_

- [x] 1.5 Parse requirements.md
  - `spec_parser/requirements_parser.py`: the line-based parser from the design, which skips fenced blocks and assigns IDs from the written numbers.
  - Tests in `tests/spec_parser/test_requirements_parser.py`: headings with and without titles; multi-line criteria; numbers with gaps keep their IDs; duplicate numbers give an error naming both lines; this repository's own `requirements.md` parses to 17 requirements.
  - _Requirements: 1.2, 1.3, 1.4, 1.5_

- [x] 1.6 Canonicalise annotations and defaults
  - `code_scanner/annotations.py`: the transformer and `ast.unparse` rules from the design.
  - Property tests in `tests/code_scanner/test_annotations.py` (Hypothesis): canonicalisation is idempotent, and every listed equivalent spelling of a generated annotation canonicalises to the same text.
  - _Requirements: 6.2_

- [x] 1.7 Extract function signatures
  - `code_scanner/declarations.py`: `extract_signature` (all five parameter kinds, defaults aligned to positions, `is_async` recorded), and `extract_class` for plain classes and their methods. Models come in task 3.1.
  - Tests in `tests/code_scanner/test_declarations.py`: each parameter kind; defaults on positional-only and keyword-only parameters; `async def`; methods keep `self`.
  - _Requirements: 4.4_

- [x] 1.8 Parse design.md interfaces and load specs
  - `spec_parser/design_parser.py`: find `## Interfaces`, read `Implements:` lines and `python` blocks, map block lines to `design.md` lines, and build declarations with `declarations.py`.
  - `spec_parser/spec_loader.py`: build a `Spec` for every spec folder and collect errors.
  - Tests in `tests/spec_parser/test_design_parser.py` and `tests/spec_parser/test_spec_loader.py`: several IDs on one line; each error case in 2.6 and 2.7 with the right line; non-`python` fences ignored; no `design.md` means no declarations; this repository's own `design.md` parses with no errors.
  - _Requirements: 1.1, 2.1, 2.2, 2.3, 2.4, 2.6, 2.7, 2.8_

- [x] 1.9 Read `@implements` tags and scan source files
  - `code_scanner/tags.py`, decorator part only: import tracking for direct, aliased and module use; string-literal arguments; the qualified pattern.
  - `code_scanner/source_scanner.py`: build `CodeElement`s for tagged functions, methods and classes, plus the methods of tagged classes; report `python_syntax` errors for files that reached it.
  - Tests in `tests/code_scanner/test_tags.py` and `tests/code_scanner/test_source_scanner.py`: each import form; a non-literal argument and a malformed ID give `tag` errors; untagged code gives no elements; a file with a syntax error and `REQ-` in a comment gives a `python_syntax` error.
  - _Requirements: 3.5, 3.12, 4.3, 4.4, 4.6_

- [x] 1.10 Link, pair and compare signatures
  - `drift/linking.py`: resolve qualified and unqualified references, `covers`, tracing, and `ambiguous_reference` errors. GHOST findings come in task 3.4.
  - `drift/pairing.py`: candidates by coverage and kind, the name pass, the mutual rename pass, and methods by name.
  - `drift/comparison.py`: `compare_signatures` with the difference kinds from the design.
  - `drift/findings.py`: ALIVE and HAUNTED findings, finding IDs, and severity.
  - Tests in `tests/drift/test_linking.py`, `test_pairing.py`, `test_comparison.py` and `test_findings.py`: the coverage cases listed in the design's Testing Strategy; an ambiguous unqualified ID; a rename paired by the rename pass; an element tagged `REQ-2` that could match two leftover declarations pairs with neither; each signature difference kind and its severity; the highest severity wins.
  - _Requirements: 3.9, 3.10, 3.11, 5.1, 5.2, 5.3, 5.4, 5.6, 5.7, 6.1, 6.3, 6.4, 10.1, 10.3, 10.4, 10.5, 10.6, 10.8_

- [x] 1.11 Render the Markdown report
  - `report/markdown_report.py`: the summary first, then sections per spec and per requirement in numeric order, with differences shown as tables.
  - Tests in `tests/report/test_markdown_report.py`: summary counts; numeric order (`REQ-2` before `REQ-10`); status words exact.
  - _Requirements: 14.3, 14.5_

- [x] 1.12 Wire the engine and `revenant scan`
  - `engine.py`: `scan_project`, which returns errors only whenever any error exists.
  - `cli.py`: `revenant scan [PATH] --format md --fail-on ...`, with exit codes 0, 1 and 2. `--format json` is accepted from task 3.9.
  - Tests in `tests/test_engine.py` and `tests/test_cli.py` with `CliRunner`: exit 0 with no drift; exit 1 with HAUNTED; exit 0 with `--fail-on DEAD` when only HAUNTED exists; exit 2 with an error and no findings; an unknown `--fail-on` status is a usage error.
  - No-network test in `tests/test_engine.py`: a scan still succeeds when `socket.socket.connect` is patched to raise, and an `ast` check finds no import of `socket`, `http`, `urllib`, `requests`, `httpx`, `openai` or `anthropic` in `spec_parser/`, `code_scanner/` or `drift/`.
  - _Requirements: 12.1, 13.1, 13.2, 13.3, 13.4, 13.5, 13.6, 13.8, 15.5_

- [x] 1.13 Build candy_ledger on the main branch
  - `examples/candy_ledger/`: a FastAPI app for a trick-or-treat candy inventory with 5 endpoints and 2 Pydantic models, tagged with `@implements`, and its spec in `.kiro/specs/candy-ledger/` (`requirements.md`, and `design.md` with `## Interfaces`). Comment tags are added in task 3.7.
  - Tests in `tests/examples/test_candy_ledger.py`: a scan gives only ALIVE findings and exits 0; changing one default in a temporary copy gives exactly one HAUNTED finding and exit 1; `app.openapi()` lists all endpoints.
  - _Requirements: 3.2, 17.1, 17.3_

- [x] 1.14 Demo checkpoint for Slice 1
  - Run `revenant scan examples/candy_ledger`: only ALIVE findings, exit 0.
  - Copy the example to a temporary folder, change one parameter default, and scan the copy: one HAUNTED finding with severity `low`, exit 1.
  - Run `revenant scan` at the repository root: declarations that are not built yet show as DEAD once task 3.3 lands. Until then, check that the run reports no errors.
  - _Requirements: 13.3, 13.4_

- [x] 2. Add the save hook and use it for the remaining slices
  - Status: `.kiro/hooks/revenant-scan-on-save.json` was created with the `createHook` tool. Its command prints the summary table and the UNTRACED line, and always exits 0. I ran the command by hand and it printed the summary. The save trigger activates at the next session start, so confirm it by saving a `.py` file in that session. If Kiro does not show the output, switch to an agent action as this task says.
  - Create the hook with Kiro's `createHook` tool, not by hand: trigger `PostFileSave`; matcher `(\.py$)|(\.kiro[\\/]specs[\\/].+\.md$)`; a command action that runs the project's environment, for example `.venv\Scripts\revenant.exe scan --format md`.
  - `revenant scan` exits 1 when it finds drift, which Kiro treats as a silent hook failure. Make the hook command always exit 0 (for example by appending `; exit 0`) so the summary is still shown.
  - Save a `.py` file and a spec file and confirm the summary is visible. If Kiro does not show a `PostFileSave` command's output, switch to an `agent` action that asks the agent to run the command and show only the summary table.
  - From here on, keep the hook on while working on this repository, and check its summary after each task.
  - _Requirements: 13.1, 14.3_

- [ ] 3. Slice 2 (target: Nov 16): schema drift, DEAD, GHOST, UNTRACED, comment tags, trailing comment tags, plain-language differences, `--show-alive`, warnings for unattached and trailing spec comments, JSON report

- [x] 3.1 Extract model fields
  - Extend `extract_class`: Pydantic and dataclass detection, field rules (`ClassVar`, `_` names and `model_config` skipped), and the default and default-factory table.
  - Tests in `tests/code_scanner/test_declarations.py`: every row of the table; `Field(...)` is required; inherited fields are not included.
  - _Requirements: 2.5, 4.5, 7.1, 7.2_

- [x] 3.2 Compare models
  - `compare_models` in `drift/comparison.py`: fields compared by name, ignoring order, using the canonical annotations and defaults.
  - Tests in `tests/drift/test_comparison.py`: each field difference kind and its severity; reordered fields give no difference; `Optional[int]` equals `int | None`.
  - _Requirements: 7.3, 7.4, 7.5_

- [x] 3.3 Report DEAD findings, UNTRACED and traced requirements
  - `drift/findings.py`: DEAD for unpaired declarations and for declared methods missing from a paired class, with no separate method findings for a DEAD class; ALIVE for traced requirements without declarations; the UNTRACED count and its ID list; hints.
  - Tests in `tests/drift/test_findings.py`: one DEAD per cause; criteria are never DEAD; a requirement with no declarations and no tags is counted as UNTRACED with no finding; a criterion tag traces its requirement; the DEAD hint names the declaration and a qualified tag.
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.5, 10.2, 10.7_

- [x] 3.4 Report GHOST findings
  - `drift/linking.py`: GHOST findings for unknown IDs and unknown spec names, one per unknown reference, each with a hint.
  - Tests in `tests/drift/test_linking.py`: an unknown ID; an unknown spec name; two unknown IDs on one element give two findings; GHOST IDs contain no line numbers.
  - _Requirements: 9.1, 9.2, 10.2, 10.7_

- [x] 3.5 Read `# spec:` comment tags
  - `code_scanner/tags.py`, comment part: `tokenize`-based reading, comments alone on their line, the upward walk that skips only decorator lines, and comma-separated IDs.
  - Tests in `tests/code_scanner/test_tags.py`: a comment above `def`; a comment above the first decorator; a comment between decorators and `def`; a blank line breaks the link; another comment breaks the link; `# spec:` text inside a string is ignored; a comment without `REQ-` is not a tag; both tag forms on one element link all IDs.
  - _Requirements: 3.6, 3.7, 3.8, 3.12_

- [x] 3.6 Write plain-language differences
  - `report/wording.py`: `describe_difference(difference)` returns one sentence for each difference kind, using the templates in design.md (Plain-language differences). Names go in backticks, values are plain text, a missing value is `none`, and a declared value and a code value are joined with an arrow. A field's status reads `Became optional` or `Became required`, and a return annotation's sentence names no function.
  - `report/markdown_report.py`: show these sentences in place of the table of raw difference kinds.
  - Tests in `tests/report/test_wording.py`: the test loops over every `DifferenceKind`, so a new kind without a sentence fails; the example sentences in the design table (Plain-language differences) come out exactly as written; a missing value shows as `none`; the same difference gives the same sentence on every call. A Markdown test checks that a HAUNTED finding shows its sentences and no raw kind name such as `parameter_default`. A subprocess test runs `revenant scan` with stdout redirected to a file and reads the arrow back as UTF-8.
  - _Requirements: 13.2, 14.4, 18.1, 18.2, 18.3, 18.5_

- [x] 3.7 Show ALIVE findings on request
  - `report/markdown_report.py`: without `show_alive`, leave ALIVE findings out and end the report with `N ALIVE (hidden; use --show-alive)` when N is above 0. Leave out spec and requirement sections that have no visible finding. With `show_alive`, list ALIVE findings in the usual order and print no hidden line. The summary table is the same either way.
  - `cli.py`: add the `--show-alive` flag to `revenant scan`. It changes no exit code.
  - Tests in `tests/report/test_markdown_report.py` and `tests/test_cli.py`: the hidden line shows the right count; no hidden line when nothing is hidden; `--show-alive` lists ALIVE findings in order; the summary counts match with and without the flag; exit codes do not change with the flag.
  - _Requirements: 13.9, 14.6, 14.7, 14.8_

- [x] 3.8 Warnings for unattached spec comments
  - `models.py`: `WarningKind` and `ScanWarning` (kind, message, location, and the qualified name of the definition that follows the comment, or none); `Report.warnings`, empty by default. The design declarations for these classes and for the two functions below are added in this task, together with the code.
  - `code_scanner/source_scanner.py`: `unattached_comment_warnings` reports each `# spec:` comment that names a `REQ-` ID and that no definition attaches to, with the messages of Requirement 19.2.
  - `drift/findings.py`: `mention_unattached_comments` adds the sentence of Requirement 19.3 to the hint of a DEAD finding whose qualified name matches the definition that follows a warned comment. The hint stays one line.
  - `engine.py`: warnings come from every file that passes the pre-filter, and they are returned with the errors when there are errors.
  - `report/markdown_report.py`: a Warnings section after the Errors section, one bullet per warning. The JSON report is task 3.9.
  - Tests in `tests/code_scanner/test_source_scanner.py`: a comment after a blank line, after code, at the end of the file, and with a malformed ID gives a warning with its message; an attached comment, a comment without `REQ-`, and `# spec:` text inside a string give none. `tests/drift/test_findings.py`: the DEAD hint gains the sentence and stays one line, and a DEAD finding with no matching warning is unchanged. `tests/test_engine.py`: warnings do not change the findings, the exit code or the errors. `tests/report/test_markdown_report.py`: the Warnings section and its place in the report.
  - _Requirements: 19.1 to 19.5_

- [x] 3.9 Output the JSON report and finish the Markdown report
  - `report/json_report.py`: serialise the model's data with `json.dumps(indent=2, ensure_ascii=False)` plus `"\n"`. Insert each difference's `message` right after its `kind`. Keep `schema_version` and `tool_version`. `cli.py`: accept `--format json`.
  - Markdown: the UNTRACED line with its IDs, hints, and the `## Ghosts` section. The JSON report lists the warnings in a `warnings` list right after `errors` (19.4).
  - Tests in `tests/report/test_json_report.py` and `tests/report/test_markdown_report.py`: the JSON contains all fields from 14.2; `message` follows `kind` and holds the sentence from `describe_difference`; scanning a fixture twice, and a CRLF copy of it, gives byte-identical JSON and Markdown; a test asserts that no absolute path or timestamp appears.
  - _Requirements: 13.7, 14.1, 14.2, 14.3, 14.4, 15.1, 15.2, 15.3, 15.4, 18.4, 19.4_

- [x] 3.10 Trailing comment tags
  - `code_scanner/tags.py`: a `# spec:` comment at the end of a `def` or `class` line, including the first line of a multi-line signature, is a tag of that definition. `definition_tags` merges it with the decorator and comment-above tags (3.13). A comment at the end of any other code line is not a tag (3.14). `attached_comment_line` ignores trailing comments, so one never attaches to the definition below it. Read each comment's position from its physical line's text, not from `token.line`, so a comment after a multi-line string is read correctly.
  - `code_scanner/source_scanner.py`: `unattached_comment_warnings` also reports each trailing comment that names `REQ-` and does not sit on a `def` or `class` line. Its message is the one of Requirement 19.6, with the file and line in front. Its kind is `trailing_comment` and its `definition` is none, so no DEAD hint changes.
  - `models.py`: `WarningKind` gains `TRAILING_COMMENT = "trailing_comment"`. In the same commit, the design declarations that change are updated to match the code: `definition_tags` gains REQ-3.13, `unattached_comment_warnings` gains REQ-19.6, and `WarningKind` gains REQ-19.6.
  - Tests in `tests/code_scanner/test_tags.py`: a trailing comment on a `def` line, a `class` line or the first line of a multi-line signature is a tag; one on a decorator line, a later signature line, a body line or a closing line is not; one without `REQ-` is silent; the line above a definition does not attach to it; text in a string is ignored; a malformed ID on a `def` line is a `tag` error at that line; a tag on a nested definition is read and has no effect. Hypothesis property test: for generated modules, a trailing tag is read exactly when it sits on a `def` or `class` line. Any existing test that expects a trailing comment on a `def` line to give no tag is changed here.
  - Tests in `tests/code_scanner/test_source_scanner.py`: the warning text, kind and `definition` none, and the design conformance check for each changed declaration. `tests/test_engine.py` and `tests/test_cli.py`: a trailing warning changes neither the findings nor the exit code. `tests/report/test_markdown_report.py`: the warning appears in the Warnings section.
  - Check: in a temporary copy of candy_ledger, a trailing tag on one route's `def` line pairs with its declaration as ALIVE, and a trailing comment inside a route body gives the warning with the exit code unchanged.
  - No mutation run in this task. Slice 2 closes with one run after it (see the working rules).
  - _Requirements: 3.13, 3.14, 19.6_

- [x] 3.11 Add comment tags to candy_ledger
  - Switch two endpoints to the `# spec:` form, one placed above its route decorator. The scan must stay ALIVE only, with UNTRACED 0.
  - Update `tests/examples/test_candy_ledger.py` to assert that both tag forms are present.
  - _Requirements: 17.2, 17.3_

- [x] 3.12 Demo checkpoint for Slice 2
  - In a temporary copy of candy_ledger: change a model field (HAUNTED), delete a tagged endpoint (DEAD), mistype a tag ID (GHOST), and remove the tags of a requirement without interfaces (UNTRACED 1).
  - Run `revenant scan <copy> --format json` and `--format md`: one finding of each kind, UNTRACED 1, exit 1. The Markdown report shows a sentence for each difference. With `--fail-on GHOST`, the run still exits 1. With `--fail-on HAUNTED` after the HAUNTED change is reverted, it exits 0.
  - Run `revenant scan <copy> --format md --show-alive`: the ALIVE findings appear, and no hidden-count line does.
  - In a copy, separate one `# spec:` comment from its definition with a blank line: one warning with its file and line appears, and the exit code is the same as before the edit.
  - _Requirements: 13.6, 13.7, 13.9, 14.1, 14.3, 14.6, 14.7, 18.3, 19.5_

- [ ] 4. Slice 3 (target: Nov 18): code-direction fixes with verification

- [x] 4.1 Render signatures and classes
  - `code_scanner/rendering.py`: one-line and wrapped signatures, `/` and `*` markers, and field lines for Pydantic models and dataclasses.
  - Property test in `tests/code_scanner/test_rendering.py` (Hypothesis): for generated signatures and class shapes, `extract(render(shape)) == shape`.
  - _Requirements: 16.1, 16.2_

- [x] 4.2 Patch signatures and fields in Python text
  - `fixes/source_patching.py`: find the signature span with `tokenize` at bracket depth 0, replace it, and keep indentation and `async`; replace, insert and delete field lines.
  - Tests in `tests/fixes/test_source_patching.py`: multi-line signatures; a return annotation containing `:` inside brackets; decorators and the docstring are unchanged. Property test (Hypothesis): every line outside the patched span is identical before and after.
  - _Requirements: 11.2_

- [x] 4.3 Write unified diffs
  - `fixes/unified_diff.py`: `difflib.unified_diff` with `a/` and `b/` paths, three lines of context, and LF line endings.
  - Tests in `tests/fixes/test_unified_diff.py`: header paths are relative; a generated diff passes `git apply --check` in a temporary repository (skipped if git is missing).
  - _Requirements: 11.4_

- [x] 4.4 Build and verify code-direction proposals
  - `fixes/proposals.py`, `code` direction: patch, re-extract, and require equality with the declaration, reporting an `internal` error otherwise; add the rename and removed-parameter notes.
  - Tests in `tests/fixes/test_proposals.py`: each difference kind gets a verified plan; the notes appear for renames and removed parameters; a forced verification failure gives an `internal` error. Property test (Hypothesis): for generated differing shapes, applying the `code` plan makes the code equal the declaration.
  - _Requirements: 11.1, 11.3, 11.5, 11.6, 11.7_

- [x] 4.5 Attach code proposals to findings and reports
  - Add the `code` proposal to each HAUNTED finding, and show it as a `diff` block with its notes in Markdown.
  - Tests: HAUNTED findings carry one `code` proposal; ALIVE, DEAD and GHOST findings carry none; reports stay byte-identical across two runs.
  - _Requirements: 11.7, 14.2, 14.4_

- [x] 4.6 Add `revenant fix --direction code`
  - `cli.py`: `revenant fix FINDING_ID --direction code [--path PATH]` runs a fresh scan and prints the diff and notes. `--direction spec` arrives in task 5.3.
  - Tests in `tests/test_cli.py`: it prints the diff and exits 0; it changes no file; an unknown ID and a non-HAUNTED finding exit 2 with a message on standard error.
  - _Requirements: 12.1, 12.2, 12.5_

- [x] 4.7 Demo checkpoint for Slice 3
  - In a temporary copy of candy_ledger with one signature drift: `revenant fix <id> --direction code --path <copy>` prints a diff. `git apply` it inside the copy, scan again: ALIVE, exit 0.
  - _Requirements: 11.5, 12.2_

- [ ] 5. Slice 4 (target: Nov 19): spec-direction fixes and `fix --apply`

- [x] 5.1 Build and verify spec-direction proposals
  - `fixes/proposals.py`, `spec` direction: patch the block's Python text, splice it back between the fences in `design.md`, re-extract, and require equality with the code.
  - Tests in `tests/fixes/test_proposals.py`: text outside the block is unchanged; a rename changes the finding ID as 11.5 allows. Property test (Hypothesis): for generated differing shapes, applying the `spec` plan makes the declaration equal the code.
  - _Requirements: 11.1, 11.5, 11.6_

- [x] 5.2 Apply fix plans safely
  - `fixes/applying.py`: check `base_sha256`, restore line endings and BOM, write to a temporary file in the same folder, and swap it in with `os.replace`.
  - Tests in `tests/fixes/test_applying.py`: a CRLF file stays CRLF; a BOM is kept; a file changed after the scan is refused and left unchanged.
  - _Requirements: 12.3, 12.4_

- [x] 5.3 Add `--direction spec` and `--apply` to `revenant fix`
  - `cli.py`: both directions, and `--apply`, which prints the changed path.
  - Tests in `tests/test_cli.py`: without `--apply` no file changes in either direction; with `--apply` the file changes and a fresh scan reports ALIVE; exit codes 0 and 2.
  - _Requirements: 12.1, 12.2, 12.3, 12.5_

- [x] 5.4 Demo checkpoint for Slice 4
  - In a temporary copy of candy_ledger with one signature drift and one schema drift: fix the first with `--direction spec --apply` and the second with `--direction code --apply`, then scan: only ALIVE findings, exit 0.
  - _Requirements: 11.5, 12.3_

- [ ] 6. Slice 5 (target: Nov 20): haunted branch, seeded drift, end-to-end tests, remaining property tests

- [x] 6.1 Write SEEDED_DRIFT.md
  - On the main branch, write `examples/candy_ledger/SEEDED_DRIFT.md` listing the four drifts to be seeded on `haunted` and the finding ID, status and severity each must produce.
  - _Requirements: 17.6_

- [x] 6.2 Create the haunted branch
  - Create `haunted` from main and, inside `examples/candy_ledger/` only, seed exactly one signature drift, one schema drift, one dead interface and one ghost tag, as listed in `SEEDED_DRIFT.md`. Commit on `haunted`, then switch back to main.
  - Check with `git diff --stat main haunted` that only `examples/candy_ledger/` differs.
  - Whenever main gets new commits later, rebase `haunted` onto main so the branch still differs only by the seeded drift.
  - _Requirements: 17.4_

- [x] 6.3 Write the end-to-end example tests
  - `tests/examples/test_candy_ledger.py`: on main, only ALIVE findings, UNTRACED 0 and exit 0. For `haunted`, extract `git archive --format=tar haunted examples/candy_ledger` with `tarfile` into a temporary folder, without switching branches, and require exactly the findings in `SEEDED_DRIFT.md` (2 HAUNTED, 1 DEAD, 1 GHOST), UNTRACED 0 and exit 1. If the `haunted` ref is missing, fail with a message saying how to fetch it.
  - _Requirements: 17.3, 17.5, 17.7_

- [x] 6.4 Add the remaining property tests
  - Order independence (Hypothesis): shuffling file discovery order gives byte-identical JSON.
  - ID stability (Hypothesis): inserting blank lines or unrelated functions keeps every finding ID.
  - _Requirements: 5.5, 10.3, 15.1, 15.3_

- [x] 6.5 Final demo
  - `git switch haunted`, then `revenant scan examples/candy_ledger`: 2 HAUNTED, 1 DEAD and 1 GHOST, each with its severity and hint, and exit 1. Show both fix proposals for one HAUNTED finding without `--apply`, then `git switch main`.
  - At the repository root, the save hook's summary shows this spec's own declarations as ALIVE.
  - _Requirements: 17.5, 11.1_

- [x] 7. Slice 6 (graveyard redesign data)

- [x] 7.1 Finding kind
  - Add `FindingKind` and the `kind` field of `Finding`. `drift/kinds.py` holds `shape_kind`, which gives each paired, DEAD and GHOST finding its kind from the shape and the qualified name. The traced requirement findings get `requirement`. Update every test that builds a `Finding`.
  - Tests: each kind from its shape (including a capitalised function name that is not a model); the JSON report carries `kind`.
  - _Requirements: 20.1 to 20.4_

- [x] 7.2 Requirement titles in the report
  - Add `Report.requirement_titles`, filled by `requirement_titles(specs)` in `engine.py`. It is keyed by `spec/REQ-N`, sorted by key, and leaves out untitled requirements. An errors-only report has an empty object.
  - Tests: keys are sorted and untitled requirements are left out; a report with errors has no titles; the JSON report carries the titles.
  - _Requirements: 21.1 to 21.4_

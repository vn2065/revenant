# Implementation Plan: spec-graveyard

The plan builds the static report first, then the browser behaviour, then the live server, then delivery. Each task ships its own tests and ends with a check you can run. The plan depends on `drift-detector-core` for the Report model, the wording (task 3.6 there) and the fix path (`apply_fix_plan`, task 5.2 there). There is no target date yet.

Working rules for every task:

- Test thoroughly before finishing the task, as the Testing section of `tech.md` describes: every listed criterion, edge cases and error paths, the whole suite passing with warnings as errors, and the task's check.
- Browser tests are marked `browser` and run from the `dev` extra. Locally they use the installed Edge (`channel="msedge"`). CI downloads Chromium and Firefox.
- Tag new Python code with `@implements("spec-graveyard/REQ-x")`. Qualified IDs are required, because `drift-detector-core` also defines `REQ-1` to `REQ-18`.
- Commit when the task is done, one commit per task, with a message naming the task and what it did, and no co-author or AI trailers.
- Update `.kiro/steering/progress-and-decisions.md` in the same commit: the task log, each decision with its reason, and each limit found.
- Never change the seeded drift on the `haunted` branch (see `examples.md`). Demos run on temporary copies.

- [ ] 1. Static report

- [x] 1.1 Page template and data
  - `graveyard/page.py`: `render_static_page` fills the template with one compact JSON object, escaped for use inside a script element (`<`, `>`, `&`, U+2028 and U+2029 become `\uXXXX`). `graveyard/assets/graveyard.html`, `graveyard.css` and `graveyard.js` hold the skeleton, the styles and the script, each with its requirements in a comment at the top.
  - Tests in `tests/graveyard/test_page.py`: two calls with the same report give identical bytes; a subject that contains `</script>` and a U+2028 stays inside the data element; the output holds no token, no absolute path and no time; no `http`, `https`, `//`, `src=`, `href=`, `url(` or `@import` refers outside the file, except the SVG namespace.
  - _Requirements: 8.2, 8.3, 12.1, 12.3_

- [x] 1.2 Messages from the shared wording
  - `page.py` adds `messages`: for each finding, the sentences that `describe_difference` gives for its differences.
  - Tests: each message equals the matching Markdown sentence for the same report, so the two forms cannot disagree.
  - _Requirements: 5.2, 8.3_

- [x] 1.3 CLI `scan --format html` and the size budget
  - `cli.py`: `--format html` writes the static page to standard output as UTF-8 bytes, with the exit codes of Requirement 13 in `drift-detector-core`. `--format json` keeps its own message until its task.
  - Tests with `CliRunner`: the output starts with `<!doctype html>`; exit codes 0, 1 and 2 follow the findings and errors; a generated report of 200 findings is smaller than 300 KB; the module imports no FastAPI or uvicorn.
  - _Requirements: 8.1, 8.6, 13.1, 14.1_

- [ ] 2. Page behaviour

- [x] 2.1 Status appearance and the night palette
  - CSS for the flicker at 0.5, 1 and 2 flickers per second, with opacity dips of 15%, 30% and 50%; the upright stone, the cracked stone over an open grave, and the wandering ghost. The ghost's start offset is the FNV-1a hash of the finding ID modulo 1000, divided by 1000. The status word is always visible.
  - Browser tests: each status has its class and its word; the flicker period is the one for its severity; the page has no animation faster than two flickers per second.
  - _Requirements: 1.1 to 1.7, 12.2_

- [ ] 2.2 Resurrection and header counts
  - The resurrection class for 0.8 s when a finding changes to ALIVE after the first load, and never on the first load. Header counts tween over 0.4 s. The UNTRACED count sits in its own element with its requirement IDs.
  - Browser tests: first load has no resurrection class; a changed status to ALIVE gets the class for 0.8 s; the counts match the report; UNTRACED is labelled as a count.
  - _Requirements: 2.1 to 2.3, 3.1 to 3.4_

- [ ] 2.3 Grouping, toggle, filters and search
  - Sections by spec, then by requirement in numeric order, then the Ghosts section. Within a requirement, HAUNTED and DEAD headstones come before ALIVE ones. A "Hide ALIVE" toggle with `aria-pressed`. Status and spec selects. A case-insensitive search over the subject, the requirement IDs and the file path. A match count in an `aria-live` paragraph.
  - Browser tests: order within a requirement; the toggle removes ALIVE headstones and back; each filter and the search narrow the list; the count matches.
  - _Requirements: 4.1 to 4.6_

- [ ] 2.4 Detail panel and fix commands
  - The panel with ID, status, severity, requirement IDs, both locations and the sentences. A HAUNTED finding shows two diffs side by side, labelled "Update spec" and "Update code", with notes. A DEAD or GHOST finding shows its hint and no diff. The static form shows `revenant fix <id> --direction <d> --apply` as text and no button.
  - Browser tests: two diff columns for HAUNTED; hint and no diff for DEAD and GHOST; no button in the static form.
  - _Requirements: 5.1 to 5.5, 8.4_

- [ ] 2.5 Keyboard navigation and focus
  - A roving `tabindex`; up and down arrows move the selection; Enter or Space opens the panel; Escape closes it and returns focus to the headstone; `/` focuses the search box when no text field has focus; a 3 px outline on `:focus-visible`.
  - Browser tests: each key; focus returns to the headstone; every control has a label.
  - _Requirements: 6.1 to 6.4_

- [ ] 2.6 Reduced motion
  - A media query removes every animation and transition; the script sets the counts at once when `prefers-reduced-motion: reduce` matches.
  - Browser tests, with reduced motion emulated: no animation runs; counts change at once; the status word is still shown.
  - _Requirements: 7.1 to 7.3_

- [ ] 2.7 Static report acceptance
  - Check that the static report offers Requirements 1 to 7, except fixing and live updates, on the candy_ledger example.
  - Browser test on the static report of the example, with the checks of tasks 2.1 to 2.6 (except fixing and live updates).
  - _Requirements: 8.5_

- [ ] 3. Live server

- [ ] 3.1 Routes, Host and Origin checks, and the token
  - `graveyard/server.py`: `create_app` with `GET /`, `GET /api/layout` and `GET /api/report`, and `POST /api/fix` (task 3.3). A middleware refuses any Host that is not `127.0.0.1:<port>` or `localhost:<port>`. The fix route refuses a foreign Origin, and a missing or wrong token (`X-Revenant-Token`, compared with `secrets.compare_digest`).
  - Tests with `TestClient`: a bad Host gives 403 on every route; a foreign Origin gives 403; a missing or wrong token gives 403; the page's findings equal a `scan_project` call on the same files.
  - _Requirements: 9.4, 9.6, 10.2, 10.3_

- [ ] 3.2 Layout stamp and content version
  - `graveyard/versions.py`: `layout_stamp` hashes the sorted relative paths, sizes and modification times of the files the scan reads; `content_version` hashes the paths and the content.
  - Tests: the stamp changes when a file's modification time changes and not otherwise; the content version changes when content changes and not for a touch alone; both ignore absolute paths.
  - _Requirements: 10.4, 11.3, 11.4_

- [ ] 3.3 Fix endpoint
  - `live_fix` and `POST /api/fix`. The order of checks is Host, Origin, token, version, then finding. A version that differs from the content version gives 409. Only HAUNTED findings of the current scan are accepted. The fix is applied with `apply_fix_plan`, then the project is scanned again, and the response carries the new report.
  - Tests: a successful HAUNTED fix changes the file and returns ALIVE in the same response; a stale version gives 409 and changes nothing; a finding that is not HAUNTED gives 400; an unknown finding gives 400; a `path` field in the body is ignored.
  - _Requirements: 10.1, 10.4 to 10.7_

- [ ] 3.4 The `serve` function and the `graveyard` command
  - `serve` checks the port with a bind to `127.0.0.1` first, prints the page address on standard error, and starts uvicorn on `127.0.0.1` only. A busy port prints the conflict and exits 2. The `graveyard [PATH] --port 8666` command imports the server only when it runs; without the extra it prints the install command and exits 2.
  - Tests: uvicorn is monkeypatched to receive `host="127.0.0.1"` and the port; a busy port exits 2 and names the port; with the server module made unimportable, the command prints the install command and exits 2.
  - _Requirements: 9.1 to 9.3, 9.5, 14.2, 14.3_

- [ ] 3.5 Live page: polling, fixing and updates
  - `render_live_page` embeds the token and the content version. The script polls `/api/layout` every 2 s while the tab is visible, stops while hidden and asks once when visible again. A changed stamp fetches `/api/report`. A changed status animates. A 409 refreshes the page and says so. Errors replace the findings. "Update spec" and "Update code" send the fix request.
  - Browser tests: polling stops while the tab is hidden (visibility emulated); a fix button updates the headstone to ALIVE; a 409 shows the refresh message; errors replace the findings.
  - _Requirements: 10.1, 11.1, 11.2, 11.5, 11.6_

- [ ] 3.6 Resurrection timing on the live page
  - Browser test on a temporary copy of the haunted example: click "Update spec" on one HAUNTED finding and measure the time until the ALIVE headstone's resurrection animation ends. The time must be under 3 s.
  - _Requirements: 2.1, 15.2_

- [ ] 4. Delivery

- [ ] 4.1 Extras and dependency lines
  - `pyproject.toml`: the `graveyard` extra (`fastapi`, `uvicorn`) and the `dev` extra (`playwright`). `tech.md` gets one justification line per dependency, and its FastAPI line now says that the `graveyard` extra is optional. The core package still runs without them.
  - Tests: the extras parse and list exactly these packages; `revenant scan --format html` runs in an environment without FastAPI.
  - _Requirements: 14.1, 14.4, 14.5_

- [ ] 4.2 CI workflow for `docs/`
  - `.github/workflows/graveyard-pages.yml`: on each push to `haunted`, install Revenant, run `revenant scan examples/candy_ledger --format html > docs/index.html`, and deploy `docs/` with GitHub Pages. GitHub Pages must be enabled when the repository goes public.
  - Tests: the workflow file exists and contains the scan command and the `haunted` trigger.
  - _Requirements: 8.7_

- [ ] 4.3 README and structure
  - `README.md` with the quick start, the two forms, and the statement that Safari is best-effort. `structure.md` gets the `graveyard/` package.
  - Tests: the README names Safari as best-effort.
  - _Requirements: 16.2_

- [ ] 4.4 Browser matrix
  - Browser tests run on Chromium and Firefox in CI, and on Edge locally.
  - Check: the browser tests pass on each engine.
  - _Requirements: 16.1, 14.5_

- [ ] 4.5 Demo checkpoint
  - On the `haunted` branch (available after `drift-detector-core` task 6.2): `revenant graveyard examples/candy_ledger`, press "Update spec" on one HAUNTED finding, and watch it turn ALIVE in under 3 s. Record the measured time in the progress notes.
  - _Requirements: 15.1, 15.2_

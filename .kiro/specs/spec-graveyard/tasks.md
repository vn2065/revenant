# Implementation Plan: spec-graveyard

The plan builds the static report first, then the redesigned browser behaviour, then the live server, then delivery. Each task ships its own tests and ends with a check you can run. The plan depends on `drift-detector-core` for the Report model, the wording (task 3.6 there), the fix path (`apply_fix_plan`, task 5.2 there) and the finding kind and requirement titles (tasks 7.1 and 7.2 there). There is no target date yet.

Working rules for every task:

- Test thoroughly before finishing the task, as the Testing section of `tech.md` describes: every listed criterion, edge cases and error paths, the whole suite passing with warnings as errors, and the task's check.
- Browser tests are marked `browser` and run from the `dev` extra. Locally they use the installed Edge (`channel="msedge"`). CI downloads Chromium and Firefox.
- Tag new Python code with `@implements("spec-graveyard/REQ-x")`. Qualified IDs are required, because `drift-detector-core` also defines `REQ-1` to `REQ-21`.
- Commit when the task is done, one commit per task, with a message naming the task and what it did, and no co-author or AI trailers.
- Update `.kiro/steering/progress-and-decisions.md` in the same commit: the task log, each decision with its reason, and each limit found.
- Never change the seeded drift on the `haunted` branch (see `examples.md`). Demos run on temporary copies.
- Rebase `haunted` onto `main` after each commit on `main`, and check that `git diff --stat main haunted` lists only the two seeded files.

- [x] 1. Static report

- [x] 1.1 Page template and data
  - `graveyard/page.py`: `render_static_page` fills the template with one compact JSON object, escaped for use inside a script element (`<`, `>`, `&`, U+2028 and U+2029 become `\uXXXX`). `graveyard/assets/graveyard.html`, `graveyard.css` and `graveyard.js` hold the skeleton, the styles and the script, each with its requirements in a comment at the top.
  - Tests in `tests/graveyard/test_page.py`: two calls with the same report give identical bytes; a subject that contains `</script>` and a U+2028 stays inside the data element; the output holds no token, no absolute path and no time; no `http`, `https`, `//`, `src=`, `href=`, `url(` or `@import` refers outside the file.
  - _Requirements: 8.2, 8.3, 12.1, 12.3_

- [x] 1.2 Messages from the shared wording
  - `page.py` adds `messages`: for each finding, the sentences that `describe_difference` gives for its differences.
  - Tests: each message equals the matching Markdown sentence for the same report, so the two forms cannot disagree.
  - _Requirements: 5.2, 8.3_

- [x] 1.3 CLI `scan --format html` and the size budget
  - `cli.py`: `--format html` writes the static page to standard output as UTF-8 bytes, with the exit codes of Requirement 13 in `drift-detector-core`.
  - Tests with `CliRunner`: the output starts with `<!doctype html>`; exit codes 0, 1 and 2 follow the findings and errors; a generated report of 200 findings is smaller than 300 KB; the module imports no FastAPI or uvicorn.
  - _Requirements: 8.1, 8.6, 13.1, 14.1_

- [x] 2. Page behaviour (redesign)

The redesign ports `reference/graveyard-prototype.html` and replaces the first version of the visuals. Task 2.1 of the first plan (status appearance, commit 37652d2) is superseded by tasks 2.3 and 2.4 below.

- [x] 2.1 Redesign spec and reference prototype
  - Adds `reference/graveyard-prototype.html`, the visual reference. Revises `requirements.md` (Requirements 1 to 8, 10 and 12, and new Requirements 17 to 19) and `design.md`. Keeps every requirement ID, so the `@implements` tags and the design blocks still line up. Records the differences from the reference in the Decisions section.
  - Check: `git diff --stat` shows only the reference file and the three spec documents, plus the progress file.
  - _Requirements: all, as revised_

- [x] 2.2 Finding kind and requirement titles (drift-detector-core tasks 7.1 and 7.2)
  - This task depends on drift-detector-core. The graveyard uses the `kind` field of each finding and the `requirement_titles` object of the report.
  - Check: the static page built from a scan of `examples/candy_ledger` carries a kind for every finding and a title for each requirement that has one. Done with drift-detector-core task 7.2; the page reads the report fields.
  - _Requirements: 17.4, 18.1_

- [x] 2.3 Static layout: moon, fog, plots, signs, outside column and names
  - Port the reference's layout into `graveyard.html`, `graveyard.css` and `graveyard.js`: the moon, the two fog bands, the header with the headline and the tally, the yard with the plots and the Outside the fence column, and the sign under each plot. The reference's `url(#stoneFill)` becomes a plain fill, so the page has no `url(`. Stones take their shape from `kind`. Names break only after an underscore.
  - Tests in `tests/graveyard/`: each kind has its shape and glyph; the sign shows the ID and the title; the name markup breaks only after `_`; the palette tokens are exact; every text element meets a contrast of 4.5:1; the page has no `url(`.
  - _Requirements: 1.2, 1.4, 1.6, 17.1 to 17.3, 17.5, 18.1 to 18.3_

- [x] 2.4 Status motion: ectoplasm, wisps and phases
  - HAUNTED shows rising ectoplasm, with cycles of 2, 1 and 0.5 s and dips of 0.85, 0.70 and 0.50. GHOST shows a wisp in the Outside the fence column on a 9 s loop. Each phase comes from the FNV-1a hash of the finding ID, as the `--offset` property.
  - Browser tests: the period and the dip for each severity (`getAnimations`); no animation faster than two cycles per second; the FNV-1a value of the sample IDs, including `a` = 0.22; the wisp is in the Outside the fence column and not in a plot.
  - _Requirements: 1.3, 1.5, 1.7, 12.2_

- [x] 2.5 Detail drawer, copy actions and live Resurrect
  - The drawer shows the ID, status, severity, requirement IDs, spec and code locations, "What drifted" (from `messages`), "What to do" for DEAD and GHOST, "Where", and "Bring it back" with the choice "Update code" or "Update spec" for HAUNTED, showing that direction's diff and notes. The static form shows the command as text with "Copy command" and "Copy diff". Live mode shows "Resurrect", which posts to `/api/fix`, and then plays the resurrection on the stone of the returned report when the finding is ALIVE.
  - Browser tests: the sentences match `messages`; the choice switches the diff; the notes show; DEAD and GHOST show a hint and no diff; the static drawer has no apply button; the copy buttons write the command and the diff text; in live mode, a stubbed endpoint (Playwright routes for the page and `/api/fix`) returns ALIVE and the resurrection plays on that stone.
  - _Requirements: 2.1, 2.4, 5.1 to 5.5, 8.4, 10.1_

- [x] 2.6 Grouping, filters, search, toggle and counts
  - The plots follow spec and requirement order, and HAUNTED and DEAD stones come before ALIVE ones. The "Hide alive" toggle with `aria-pressed`, the status and spec selects, the search and the `aria-live` count. The header counts tween over 0.4 s. The UNTRACED count sits in its own element with its IDs.
  - Browser tests: order inside a plot; the toggle removes ALIVE stones and back; each select and the search narrow the list; the count matches; the headline and tally match the summary.
  - _Requirements: 2.3, 3.1 to 3.4, 4.1 to 4.6, 19.1 to 19.4_

- [x] 2.7 Keyboard navigation and focus
  - A roving `tabindex` over the stones and wisps; up and down arrows move the selection; Enter or Space opens the drawer; Escape closes it and returns focus to the stone; `/` focuses the search box when no text field has focus; a 3 px outline on `:focus-visible`.
  - Browser tests: each key; focus returns to the stone that opened the drawer; every control has a label.
  - _Requirements: 6.1 to 6.4_

- [x] 2.8 Reduced motion
  - A media query removes every animation and transition; the script sets the counts at once when `prefers-reduced-motion: reduce` matches.
  - Browser tests, with reduced motion emulated: no animation runs; counts change at once; the status words are still shown.
  - _Requirements: 7.1 to 7.3_

- [x] 2.10 Untraced disclosure and no horizontal scroll
  - The tally reads "Untraced: N requirements". The number is a button with `aria-expanded` and `aria-controls`, which opens and closes the list of IDs. The list wraps inside its box. The plot row of each spec wraps, so no plot widens the page. The toast stays within the viewport.
  - Browser tests on a report with 25 untraced IDs: the label and the count; `aria-expanded` changes with a click and the list shows; the page has no horizontal scroll at 1280 px and at 390 px; the IDs wrap.
  - _Requirements: 3.3 to 3.5, 20.1, 20.2_

- [x] 2.11 Spec sections and problems first
  - One `section` per spec, in name order, headed by an `h2` with the spec name, including for single-spec reports. Inside a section, plots sort by worst status (DEAD, HAUNTED, ALIVE), then highest severity, then numeric requirement ID. Stones inside a plot keep HAUNTED and DEAD before ALIVE.
  - Browser tests on a report with two specs that both have REQ-1: two sections, headed by their names in order, each holding its own REQ-1 plot; the plot order of one section follows status, then severity, then numeric ID (REQ-2 before REQ-10).
  - _Requirements: 4.1, 4.2_

- [x] 2.12 Fix command never breaks a token
  - The fix command sits on one line (`nowrap`). A command wider than the drawer scrolls inside its own box.
  - Browser tests at 1280 px and at 390 px: the `--apply` flag and the finding ID stay on the command's single line (the box is one line high); the page does not scroll horizontally.
  - _Requirements: 5.6, 20.3_

- [x] 2.13 Headline nouns
  - The headline names interfaces for HAUNTED and DEAD findings of kinds function, method, class and model, and requirements for requirement-level ones. Numbers and verbs agree: "Seven interfaces are dead.", "One requirement is haunted."
  - Tests: the headline function for each noun and count; the browser headline on the sample report.
  - _Requirements: 19.1, 19.5_

- [x] 2.14 Sentence-case status words
  - HAUNTED, DEAD and GHOST stones show their status word in sentence case. An ALIVE stone keeps the word as visually hidden text.
  - Browser tests: each non-ALIVE word has its sentence-case text and is visible; each ALIVE word is in the page, not visible, and the stone still has its label.
  - _Requirements: 1.1, 7.3_

- [x] 2.15 Names of two lines and aligned signs
  - Each name box has a height of two lines. Stones and signs align across plots.
  - Browser tests: all name boxes on the sample have the same height; the sign of each plot starts at the same height.
  - _Requirements: 18.4_

- [x] 2.16 Empty fence
  - With no GHOST finding the fence column shows "No ghosts tonight." and narrows. With a GHOST finding it shows the wisps.
  - Browser tests: the text and a narrower column with no ghosts; the wisp and a wider column with one.
  - _Requirements: 21.1, 21.2_

- [x] 2.9 Static report acceptance
  - Check that the static report offers Requirements 1 to 8, except live resurrection and live updates, on the `candy_ledger` example, on main and on `haunted`.
  - Browser test on the static report of the example, with the checks of tasks 2.3 to 2.8 (except live resurrection and live updates).
  - _Requirements: 8.5_

- [x] 3. Live server

- [x] 3.1 Routes, Host and Origin checks, and the token
  - `graveyard/server.py`: `create_app` with `GET /`, `GET /api/layout` and `GET /api/report`, and `POST /api/fix` (task 3.3). A middleware refuses any Host that is not `127.0.0.1:<port>` or `localhost:<port>`. The fix route refuses a foreign Origin, and a missing or wrong token (`X-Revenant-Token`, compared with `secrets.compare_digest`).
  - Tests with `TestClient`: a bad Host gives 403 on every route; a foreign Origin gives 403; a missing or wrong token gives 403; the page's findings equal a `scan_project` call on the same files.
  - _Requirements: 9.4, 9.6, 10.2, 10.3_

- [x] 3.2 Layout stamp and content version
  - `graveyard/versions.py`: `layout_stamp` hashes the sorted relative paths, sizes and modification times of the files the scan reads; `content_version` hashes the paths and the content.
  - Tests: the stamp changes when a file's modification time changes and not otherwise; the content version changes when content changes and not for a touch alone; both ignore absolute paths.
  - _Requirements: 10.4, 11.3, 11.4_

- [x] 3.3 Fix endpoint
  - `live_fix` and `POST /api/fix`. The order of checks is Host, Origin, token, version, then finding. A version that differs from the content version gives 409. Only HAUNTED findings of the current scan are accepted. The fix is applied with `apply_fix_plan`, then the project is scanned again, and the response carries the new report.
  - The response also carries messages (the sentences of each finding, as in the static page), which the drawer uses in live mode.
  - Tests: a successful HAUNTED fix changes the file and returns ALIVE in the same response; a stale version gives 409 and changes nothing; a finding that is not HAUNTED gives 400; an unknown finding gives 400; a `path` field in the body is ignored.
  - _Requirements: 10.1, 10.4 to 10.7_

- [x] 3.4 The `serve` function and the `graveyard` command
  - `serve` checks the port with a bind to `127.0.0.1` first, prints the page address on standard error, and starts uvicorn on `127.0.0.1` only. A busy port prints the conflict and exits 2. The `graveyard [PATH] --port 8666` command imports the server only when it runs; without the extra it prints the install command and exits 2.
  - Tests: uvicorn is monkeypatched to receive `host="127.0.0.1"` and the port; a busy port exits 2 and names the port; with the server module made unimportable, the command prints the install command and exits 2.
  - _Requirements: 9.1 to 9.3, 9.5, 14.2, 14.3_

- [x] 3.5 Live page: polling, Resurrect and updates
  - `render_live_page` embeds the token and the content version. The script polls `/api/layout` every 2 s while the tab is visible, stops while hidden and asks once when visible again. A changed stamp fetches `/api/report`. A changed status animates. A 409 refreshes the page and says so. Errors replace the findings. "Resurrect" in the drawer sends the fix request for the chosen direction (task 2.5 provides the button and the request).
  - Browser tests: polling stops while the tab is hidden (visibility emulated); Resurrect turns the stone ALIVE; a 409 shows the refresh message; errors replace the findings.
  - _Requirements: 10.1, 11.1, 11.2, 11.5, 11.6_

- [x] 3.6 Resurrection timing on the live page
  - Browser test on a temporary copy of the haunted example: press "Resurrect" on one HAUNTED finding and measure the time until the ALIVE stone's resurrection animation ends. The time must be under 3 s.
  - _Requirements: 2.1, 15.2_

- [x] 3.7 Headline drops the repeated noun
  - "Two interfaces are haunted, one is dead, and one ghost wanders outside the fence." A later clause with the same noun drops it. A different noun is stated again ("two requirements are haunted and one interface is dead").
  - Browser tests: the sample and the headline cases of `test_headline.py` read as above.
  - _Requirements: 19.5_

- [x] 3.8 Long names shrink instead of clipping
  - A name longer than about 14 characters with no underscore gets a smaller font, from 11 px, and a longer one from 9 px. The name box does not clip it.
  - Browser test: a 23-character name with no underscore has a font size below 13 px and does not overflow its box.
  - _Requirements: 18.5_

- [x] 3.9 Spec sections sort problems first
  - The spec sections sort by the worst status of their plots (DEAD, HAUNTED, ALIVE), then by the highest severity, then by spec name.
  - Browser test: a spec with an ALIVE plot only sorts after a spec with a DEAD plot.
  - _Requirements: 4.1_

- [ ] 4. Delivery

- [x] 4.1 Extras and dependency lines
  - `pyproject.toml`: the `graveyard` extra (`fastapi`, `uvicorn`). The `dev` extra already holds `playwright` (task 2.1 of the first plan). `tech.md` gets one justification line for each new dependency, and its FastAPI line now says that the `graveyard` extra is optional. The core package still runs without them.
  - Tests: the extras parse and list exactly these packages; `revenant scan --format html` runs in an environment without FastAPI.
  - _Requirements: 14.1, 14.4, 14.5_

- [x] 4.2 CI workflow for `docs/`
  - `.github/workflows/graveyard-pages.yml`: on each push to `haunted`, install Revenant, run `revenant scan examples/candy_ledger --format html > docs/index.html`, and deploy `docs/` with GitHub Pages. GitHub Pages must be enabled when the repository goes public.
  - Tests: the workflow file exists and contains the scan command and the `haunted` trigger.
  - _Requirements: 8.7_
  - Done differently (Nov 28): `docs/index.html` is generated from `haunted` and committed, and Pages serves `main` from `/docs`, so the demo URL does not depend on a deploy job. `.github/workflows/ci.yml` runs the tests and fails when `docs/index.html` no longer matches the haunted example.

- [x] 4.3 README and structure
  - `README.md` with the quick start, the two forms, and the statement that Safari is best-effort. `structure.md` gets the `graveyard/` package.
  - Tests: the README names Safari as best-effort.
  - _Requirements: 16.2_

- [ ] 4.4 Browser matrix
  - Browser tests run on Chromium and Firefox in CI, and on Edge locally.
  - Check: the browser tests pass on each engine.
  - _Requirements: 16.1, 14.5_

- [x] 4.5 Demo checkpoint
  - On the `haunted` branch (available after `drift-detector-core` task 6.2): `revenant graveyard examples/candy_ledger`, press "Resurrect" on one HAUNTED finding, and watch it turn ALIVE in under 3 s. Record the measured time in the progress notes.
  - _Requirements: 15.1, 15.2_






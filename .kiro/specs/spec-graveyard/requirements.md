# Requirements Document: spec-graveyard

**Status: final, revised for the redesign.** The redesign follows the visual reference `reference/graveyard-prototype.html`. Requirements 1 to 8 and 12 were revised, Requirements 17 to 19 are new, and the rest are unchanged. Where the reference and this document differ, this document governs. The differences are listed in the Decisions section.

## Introduction

spec-graveyard is the visual front end of Revenant. It turns the findings of `drift-detector-core` into a graveyard at night. Each requirement is a plot with a stone for each interface that implements it, and a sign with its ID and title. An ALIVE interface stands as an upright stone. A HAUNTED interface has ectoplasm rising from its stone. A DEAD interface is a cracked stone above an open grave. A GHOST is a wisp outside the fence, which holds code that claims a requirement no spec defines.

The graveyard has two forms. `revenant scan --format html` writes one self-contained HTML file that makes no network request. `revenant graveyard` serves a live page on 127.0.0.1. The live page re-scans when project files change, and it can apply a fix from a button.

The graveyard shows findings. It never decides drift. It uses the engine, the plain-language sentences, the fix proposals and the requirement titles of `drift-detector-core`, and it uses the status words ALIVE, HAUNTED, DEAD and GHOST and the count label UNTRACED exactly as the product vocabulary defines them.

Out of scope: accounts, multi-user editing, languages other than Python, and LLM-judged behaviour.

## Glossary

- **Graveyard**: the HTML page, in its static or live form.
- **Static report**: the single HTML file that `revenant scan --format html` writes.
- **Live server**: the local server that `revenant graveyard` starts. It binds to 127.0.0.1 only.
- **Plot**: the group of stones for one requirement, with its ground and its sign.
- **Stone**: the shape that shows one finding. Its outline depends on the finding's kind (Requirement 17). An ALIVE finding's stone is upright.
- **Sign**: the label under a plot. It shows the requirement ID and its title (Requirement 18).
- **Ectoplasm**: the rising glow over a HAUNTED stone.
- **Wisp**: the small amber light that shows a GHOST, in the column Outside the fence.
- **Outside the fence**: the column for GHOST findings.
- **Drawer**: the panel that shows the details of one finding.
- **Resurrection**: the animation played in live mode when a finding changes to ALIVE. The grave opens and the stone rises.
- **Reduced motion**: the reader's system setting `prefers-reduced-motion: reduce`.
- **Token**: a random value that the live server creates at each start and embeds in the page it serves.
- **Own origin**: the origin of the live server, `http://127.0.0.1:<port>` or `http://localhost:<port>`.
- **Content version**: a SHA-256 hash of the contents of every project file that the scan reads.
- **Finding, status, severity, kind, hint, diff, fix proposal, UNTRACED, requirement title**: as defined in `drift-detector-core`.

## Requirements

### Requirement 1: Status appearance

**User Story:** As a developer, I want each status to look like its meaning, so that I can read the graveyard at a glance.

#### Acceptance Criteria

1. THE Graveyard SHALL label each finding with its status word, in sentence case: "Haunted", "Dead" or "Ghost" are visible on their stones. The word of an ALIVE stone is visually hidden, but it stays in the page for screen readers. The uppercase vocabulary terms ALIVE, HAUNTED, DEAD and GHOST remain in the report data and in the Markdown report.
2. THE Graveyard SHALL draw an ALIVE finding as an upright stone in lichen green, with moss at its foot.
3. WHILE a HAUNTED finding is shown, THE Graveyard SHALL move its ectoplasm up and down on a cycle of 2 s for low severity, 1 s for medium and 0.5 s for high, which is 0.5, 1 and 2 cycles per second. At the midpoint of each cycle it SHALL dip the ectoplasm's opacity to 85%, 70% and 50% for those severities.
4. THE Graveyard SHALL draw a DEAD finding as a cracked stone in oxblood, tilted above an open grave.
5. THE Graveyard SHALL draw each GHOST finding as a wisp in amber in the column Outside the fence. A GHOST has no stone. Its wisp bobs on a 9 s loop.
6. THE Graveyard SHALL use the palette of the reference: night `#161b2e`, bone `#eae4d3`, mist `#9097ad`, lichen `#9db59a` for ALIVE, ectoplasm `#7fe3d4` for HAUNTED, oxblood `#c0645a` for DEAD and wisp `#e7b65c` for GHOST. Every text element SHALL have a contrast ratio of at least 4.5:1 against its background.
7. THE Graveyard SHALL change appearance only by eased opacity and transform transitions, and no animation SHALL run faster than two cycles per second.

### Requirement 2: Resurrection

**User Story:** As a developer who has just applied a fix, I want to see the finding come back to life, so that I know the fix worked.

#### Acceptance Criteria

1. WHEN, in live mode, a finding changes to ALIVE after a fix or an edit, THE Graveyard SHALL play the resurrection animation, which lasts 0.8 seconds, on the stone of the new scan result.
2. WHEN a finding changes to any status other than ALIVE, THE Graveyard SHALL play that status's motion and SHALL NOT play the resurrection animation.
3. IF a finding is already ALIVE when the page first loads, THEN THE Graveyard SHALL show it upright and SHALL NOT play the resurrection animation.
4. THE static form SHALL NOT play the resurrection animation, because its findings do not change.

### Requirement 3: Header counts

**User Story:** As a developer, I want the totals in the header at a glance, so that I know how much drift there is.

#### Acceptance Criteria

1. THE Graveyard SHALL show in its tally line the number of ALIVE, HAUNTED, DEAD and GHOST findings, each with a dot in its status colour.
2. WHEN one of these numbers changes, THE Graveyard SHALL animate the change from the old number to the new one over 0.4 seconds.
3. THE Graveyard SHALL show the UNTRACED count in its own element, apart from the four status counts, labelled as a count of requirements and not as a status.
4. THE Graveyard SHALL list the UNTRACED requirement IDs next to the UNTRACED count, as the Markdown summary does.
5. THE Graveyard SHALL show the UNTRACED count as "Untraced: N requirements", as a button with `aria-expanded` that opens and closes the list of IDs. The list wraps inside the header (Requirement 20.2).

### Requirement 4: Grouping, filtering and search

**User Story:** As a developer with many findings, I want to group, filter and search them, so that I can focus on one spec or one kind of drift.

#### Acceptance Criteria

1. THE Graveyard SHALL draw a section for each spec, headed by the spec's name as a second-level heading. The section holds one plot for each requirement of that spec. A single-spec report shows its section too. The sections SHALL sort problems first, by the worst status of their plots (DEAD, then HAUNTED, then ALIVE), then by the highest severity, then by spec name.
2. WITHIN each spec section, THE Graveyard SHALL order the plots by their worst status (DEAD, then HAUNTED, then ALIVE), then by highest severity, then by numeric requirement ID, so that REQ-2 comes before REQ-10. WITHIN each plot, THE Graveyard SHALL list HAUNTED and DEAD stones before ALIVE stones.
3. THE Graveyard SHALL show ALIVE stones by default, and SHALL offer a "Hide alive" toggle with `aria-pressed` that removes them from view.
4. THE Graveyard SHALL let the user filter findings by status and by spec, with one select for each.
5. WHEN the user types in the search box, THE Graveyard SHALL show only the findings whose subject, requirement IDs or file path contain the typed text, ignoring letter case.
6. THE Graveyard SHALL show in an `aria-live` paragraph how many findings match the current filters, search and toggle. Wisps take part in the filters, the search and the count.

### Requirement 5: Detail drawer

**User Story:** As a developer, I want the details of one finding and its fix options together, so that I can choose which side is right.

#### Acceptance Criteria

1. WHEN the user selects a finding, THE Graveyard SHALL open a drawer that shows its ID, status, severity, requirement IDs, spec location and code location.
2. THE drawer SHALL show, under "What drifted", one plain-language sentence for each difference of a HAUNTED finding, using the same sentences as the Markdown report.
3. WHEN a HAUNTED finding is selected, THE drawer SHALL show under "Bring it back" two choices, "Update code" and "Update spec". The chosen direction's diff is shown, with the notes that come with it. The choice defaults to "Update code".
4. WHEN a DEAD or GHOST finding is selected, THE drawer SHALL show its one-line hint under "What to do" and SHALL show no diff.
5. WHEN a code diff renames a name or removes a parameter, THE drawer SHALL show the note that comes with that diff.
6. THE drawer SHALL show the fix command on one line, so that no token of it breaks across lines. A command wider than the drawer SHALL scroll inside its own box (Requirement 20.3).

### Requirement 6: Keyboard navigation

**User Story:** As a keyboard user, I want to move through the graveyard without a mouse, so that I can use every feature.

#### Acceptance Criteria

1. THE Graveyard SHALL move the selection through the visible stones and wisps with the up and down arrow keys. Enter or Space SHALL open the drawer of the selected finding.
2. WHEN the drawer is open, THE Graveyard SHALL close it when the user presses Escape, and SHALL return focus to the stone or wisp that opened it.
3. WHEN the user presses the `/` key while no text field has focus, THE Graveyard SHALL move focus to the search box.
4. THE Graveyard SHALL show a 3 px focus outline on every control with `:focus-visible`, and SHALL give every control a text label that a screen reader can announce.

### Requirement 7: Reduced motion

**User Story:** As a user who is sensitive to motion, I want the graveyard without animation, so that I can read it comfortably.

#### Acceptance Criteria

1. WHILE the reader's system asks for reduced motion, THE Graveyard SHALL show every status in its still form, with no ectoplasm, wisp, entrance, resurrection or drawer transition.
2. WHILE the reader's system asks for reduced motion, THE Graveyard SHALL show changes to the header counts at once, without animation.
3. THE Graveyard SHALL show each finding's status word in both modes, so that no information depends on motion alone.

### Requirement 8: Static HTML report

**User Story:** As a team that publishes its specs, I want one HTML file with the graveyard, so that I can host it anywhere without a server.

#### Acceptance Criteria

1. WHEN `revenant scan --format html` runs, THE CLI SHALL write one self-contained HTML document to standard output, with its styles, scripts and data inline.
2. THE static report SHALL make no network request when it is opened, and SHALL NOT load any script, style, font or image from another address or from a content delivery network.
3. THE static report SHALL show the same findings, counts and differences as the Markdown and JSON reports of the same scan.
4. THE drawer of the static report SHALL show the `revenant fix <id> --direction <d> --apply` command for each diff as plain text, with a "Copy command" button and a "Copy diff" button that copy text to the clipboard. THE static report SHALL NOT contain a button that applies a fix.
5. THE static report SHALL offer the interface of Requirements 1 to 7, except live resurrection and live updates.
6. WHEN `revenant scan --format html` runs, THE CLI SHALL use the exit codes of Requirement 13 in `drift-detector-core`.
7. THE repository SHALL include a CI workflow that, on each push to the `haunted` branch, regenerates `docs/index.html` from `examples/candy_ledger` with `revenant scan --format html` and publishes `docs/` through GitHub Pages.

### Requirement 9: Live server

**User Story:** As a developer working in Kiro, I want a local graveyard that follows my edits, so that I can watch drift appear and disappear.

#### Acceptance Criteria

1. WHEN `revenant graveyard [PATH] --port 8666` runs, THE live server SHALL listen on 127.0.0.1 only, and SHALL NOT listen on any other address.
2. WHEN the live server starts, THE CLI SHALL print the address of the page on standard error.
3. IF the chosen port is already in use, THEN THE CLI SHALL report the conflict on standard error, SHALL exit with code 2, and SHALL NOT choose another port.
4. THE live server SHALL run the same scan as `revenant scan`, so that its findings match the scan of the same files.
5. WHEN no port is given, THE live server SHALL listen on port 8666.
6. IF a request has a Host header other than `127.0.0.1:<port>` or `localhost:<port>`, THEN THE live server SHALL refuse the request with an error status.

### Requirement 10: Fixing from the live page

**User Story:** As a developer, I want to apply a fix from the page, so that I do not have to copy a command.

#### Acceptance Criteria

1. WHEN the user presses "Resurrect" in the drawer of a HAUNTED finding, THE live server SHALL apply the fix for the chosen direction in the same way as `revenant fix <finding-id> --direction spec|code --apply`.
2. IF a fix request does not carry the token that the live server embedded in its page, THEN THE live server SHALL refuse the request, SHALL change no file, and SHALL return an error status.
3. IF a fix request has an Origin header that is not the server's own origin, THEN THE live server SHALL refuse the request, SHALL change no file, and SHALL return an error status.
4. IF the project's content version differs from the content version of the scan that the page shows, THEN THE live server SHALL refuse the fix, SHALL change no file, and SHALL tell the page that the files changed since its last scan.
5. THE live server SHALL accept fix requests only for a finding ID in its current scan, and SHALL NOT accept a file path from the request.
6. WHEN a fix is applied, THE live server SHALL re-scan the project and SHALL return the new findings in the same response, without waiting for the next poll.
7. THE live server SHALL apply fixes only to HAUNTED findings, as `revenant fix` does.

### Requirement 11: Keeping current

**User Story:** As a developer editing code, I want the graveyard to follow my files, so that it always shows the files as they are now.

#### Acceptance Criteria

1. WHILE the live page is open and its tab is visible, THE live page SHALL ask the live server every 2 seconds whether any project file has changed.
2. WHILE the tab is hidden, THE live page SHALL NOT ask the live server, and SHALL ask once when the tab becomes visible again.
3. WHEN a project file was added, removed or modified, as shown by the file list and the modification times, THE live server SHALL re-scan the project, and THE live page SHALL show the new findings.
4. WHEN no project file has changed, THE live server SHALL NOT re-scan the project.
5. WHEN a finding's status differs from its status in the previous scan, THE live page SHALL animate that change and SHALL leave the other findings as they are.
6. IF a re-scan reports errors, THEN THE live page SHALL show those errors in place of the findings, as the CLI does, and SHALL NOT show partial findings.

### Requirement 12: Determinism

**User Story:** As a developer who commits the static report or compares runs, I want identical input to give identical HTML, so that a change in the file means a real change.

#### Acceptance Criteria

1. WHEN the same project content is scanned twice, THE static report SHALL be byte-identical both times.
2. THE Graveyard SHALL derive the starting phase of each ectoplasm cycle and each wisp's loop from the finding ID, as the FNV-1a hash of the ID modulo 1000 divided by 1000, and not from random numbers or the clock. The same findings look the same each time they render.
3. THE static report SHALL NOT contain the live server's token, a timestamp, an absolute path, a user name or a host name.

### Requirement 13: Size of the static report

**User Story:** As a team that commits the static report, I want it to stay small, so that it does not bloat the repository.

#### Acceptance Criteria

1. THE static report SHALL be smaller than 300 KB for a scan with 200 findings.

### Requirement 14: Optional dependencies

**User Story:** As a developer who only needs the CI check, I want Revenant to install without the web stack, so that the core tool stays small.

#### Acceptance Criteria

1. THE `revenant` package SHALL run `revenant scan` in every format, including `--format html`, without FastAPI or uvicorn installed.
2. WHERE the `graveyard` extra is installed, THE CLI SHALL run `revenant graveyard`.
3. IF `revenant graveyard` runs without the `graveyard` extra, THEN THE CLI SHALL print on standard error the command that installs the extra, and SHALL exit with code 2.
4. THE `graveyard` extra SHALL contain FastAPI and uvicorn only.
5. THE Playwright browser tests SHALL come from the `dev` extra only, SHALL drive the Microsoft Edge already installed on the developer's machine through `channel="msedge"`, and SHALL download Chromium only in CI. THE `revenant` package SHALL NOT depend on Playwright.

### Requirement 15: Demo target

**User Story:** As a demo presenter, I want to show a broken spec coming back to life in seconds, so that the value is clear in one take.

#### Acceptance Criteria

1. THE demo SHALL run on the `haunted` branch of `examples/candy_ledger`, which shows ALIVE, HAUNTED, DEAD and GHOST findings.
2. WHEN the presenter presses "Resurrect" on a HAUNTED finding in live mode, THE finding SHALL show ALIVE in under 3 seconds from the click to the end of the 0.8-second resurrection animation.

### Requirement 16: Browser support

**User Story:** As a developer on any of the common browsers, I want the graveyard to work, so that the tool is usable without switching browsers.

#### Acceptance Criteria

1. THE Graveyard SHALL work in the latest stable versions of Google Chrome, Microsoft Edge and Mozilla Firefox.
2. THE README SHALL state that Safari is supported on a best-effort basis.

### Requirement 17: Stone shape by kind

**User Story:** As a developer, I want the shape of a stone to tell me what kind of thing it is, so that I can read functions, classes and requirements apart without reading names.

#### Acceptance Criteria

1. THE Graveyard SHALL draw a finding of kind `function` or `method` as an arched stone.
2. THE Graveyard SHALL draw a finding of kind `class` or `model` as a tablet stone.
3. THE Graveyard SHALL draw a finding of kind `requirement` as a small marker stone.
4. THE Graveyard SHALL take the shape from the `kind` field of the finding in the report, and SHALL NOT infer it from the letter case of a name.
5. EACH stone SHALL carry a glyph for its kind (`ƒ` for function and method, `C` for class, `{ }` for model and `§` for requirement), and its label SHALL name the kind in words.

### Requirement 18: Plots, signs and names

**User Story:** As a reader, I want each plot labelled with its requirement and its title, and names that break cleanly, so that the page is easy to scan.

#### Acceptance Criteria

1. THE Graveyard SHALL show on each plot's sign the requirement ID and, when the report gives one, the title from `requirement_titles` for that requirement.
2. THE Graveyard SHALL break a name across lines only after an underscore, and SHALL NOT break a name inside a word.
3. THE Graveyard SHALL draw signs and names as text, so that they can be selected and read by a screen reader.
4. THE Graveyard SHALL give every name a height of two lines, so that the stones and signs of all plots align.
5. A name longer than about 14 characters with no underscore SHALL render at a smaller font size, so that it fits its column without clipping.

### Requirement 19: Headline and tally

**User Story:** As a developer, I want a plain sentence that states the state of the graveyard, so that I know the state before I read the stones.

#### Acceptance Criteria

1. THE Graveyard SHALL show a headline sentence in the header, built from the counts of HAUNTED, DEAD and GHOST findings. For example: "Two findings are haunted, one is dead, and one ghost wanders outside the fence."
2. WHEN there are no HAUNTED, DEAD or GHOST findings, THE headline SHALL read "Everything is alive. Rest easy."
3. THE headline SHALL be a pure function of the counts, so that the same counts always give the same sentence.
4. THE headline and the tally SHALL NOT state a status count that differs from the report's summary.
5. THE headline SHALL name interfaces for HAUNTED and DEAD findings of kind function, method, class or model, and requirements for those of kind requirement, with the number and verb that agree with them. The noun is stated once: a later clause with the same noun drops it. For example: "Seven interfaces are dead." and "Two interfaces are haunted, one is dead, and one ghost wanders outside the fence."

### Requirement 20: Layout at scale

**User Story:** As a developer with a large spec, I want the page to fit a phone and a laptop without sideways scrolling, so that a long report stays readable.

#### Acceptance Criteria

1. AT a viewport width of 1280 px and of 390 px, THE Graveyard SHALL NOT scroll horizontally.
2. THE untraced list SHALL wrap its IDs inside its own box, however many there are.
3. THE fix command in the drawer SHALL NOT overflow the page. Where it is wider than the drawer, it SHALL scroll inside its own box.

### Requirement 21: Empty fence

**User Story:** As a reader of a clean project, I want the fence column to say that nothing is outside it, so that its empty space is not mistaken for a broken page.

#### Acceptance Criteria

1. WHEN the report has no GHOST finding, THE Graveyard SHALL show "No ghosts tonight." in the fence column, and SHALL narrow the column.
2. WHEN the report has a GHOST finding, THE Graveyard SHALL show the wisps as Requirement 1.5 says.

## Decisions

The eight answers to the questions of the first draft still stand, except where the redesign decisions below change them.

1. Token: yes. Fix requests are also refused when their Origin header is not the server's own origin (Requirements 10.2 and 10.3).
2. ALIVE stones are shown by default, after the problems in their plot, with a "Hide alive" toggle (Requirements 4.2 and 4.3).
3. HAUNTED motion: ectoplasm cycles at 0.5, 1 and 2 cycles per second for low, medium and high severity, with its opacity dipping by 15%, 30% and 50% (Requirements 1.3 and 1.7). The redesign kept these periods and dips.
4. Timing: 3 seconds from the click to the end of the 0.8-second animation (Requirement 15.2). The design budgets about 2.2 seconds for the server's fix and re-scan.
5. Keeping current: the page polls every 2 seconds, pauses while the tab is hidden, and the server re-scans only on a change (Requirements 11.1 to 11.4).
6. Playwright uses the installed Edge locally, and downloads Chromium only in CI (Requirement 14.5).
7. Static file for GitHub Pages: a CI job regenerates `docs/` from the `haunted` branch on each push (Requirement 8.7).
8. Browsers: latest Chrome, Edge and Firefox are required; Safari is best-effort and stated in the README (Requirement 16).

Requirement 9.6 (Host header check) and Requirement 10.3 (Origin check) protect against DNS rebinding and cross-site requests.

### Redesign decisions (reference prototype)

- **Kind on findings.** The shape of a stone comes from a `kind` field that `drift-detector-core` adds to each finding (its Requirement 20). Capitalisation is not used. Reason: a name's case does not say whether it is a function, a class or a model.
- **Requirement titles.** The report carries `requirement_titles`, keyed by `spec/REQ-N` (drift-detector-core Requirement 21). Signs show these titles. Reason: the page must not read requirements.md itself.
- **Outside the fence replaces edge wandering.** GHOST wisps sit in their own column, as the reference does. This closes the earlier limit that a ghost moved along one edge only.
- **Choice instead of side by side.** Requirement 5.3 now shows one diff at a time, chosen by "Update code" or "Update spec", as the reference does. Reason: two diffs side by side do not fit a drawer on a narrow screen.
- **Status and spec selects kept.** The reference has no selects. Requirement 4.4 still applies, so the port adds them.
- **"Hide alive" label.** The reference labels the toggle "Show alive". This document keeps the label of Requirement 4.3, "Hide alive", with `aria-pressed` set while ALIVE stones are hidden.
- **No `url(` in the page.** The reference fills DEAD slabs with `url(#stoneFill)`. The page must not contain `url(` (Requirement 8.2 check), so the port uses a plain fill colour.
- **Copy buttons in static form.** The static drawer offers "Copy command" and "Copy diff" instead of "Resurrect" (Requirement 8.4). Copy buttons copy text only and apply nothing.
- **Live Resurrect.** In live mode the drawer shows "Resurrect", which calls the fix endpoint, and plays the resurrection on the rescanned result (Requirements 2.1 and 10.1).
- **Headline wording.** The headline counts findings, not specs, so that it matches the tally.

## Notes

- FastAPI and uvicorn (the `graveyard` extra) need a one-line justification in `tech.md` in the same change that adds them. Playwright (the `dev` extra) is already justified there.
- Once the code exists, the Python parts of this feature carry `@implements("spec-graveyard/REQ-x")` tags, as `tech.md` requires. The redesign adds no Python declarations, because the page reads `kind` and `requirement_titles` from the report that `drift-detector-core` provides.
- GitHub Pages must be enabled in the repository settings when the repository goes public (Requirement 8.7). This is a repository setting, not code.

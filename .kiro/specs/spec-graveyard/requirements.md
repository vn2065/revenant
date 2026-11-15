# Requirements Document: spec-graveyard

**Status: final.** The open questions were answered on the date recorded in the Decisions section. The requirements below include those answers.

## Introduction

spec-graveyard is the visual front end of Revenant. It turns the findings of `drift-detector-core` into a graveyard. An ALIVE interface stands as an upright headstone. A HAUNTED interface flickers with its ghost. A DEAD interface is a cracked headstone above an open grave. A GHOST is a spirit that wanders at the edge of the page.

The graveyard has two forms. `revenant scan --format html` writes one self-contained HTML file that makes no network request. `revenant graveyard` serves a live page on 127.0.0.1. The live page re-scans when project files change, and it can apply a fix from a button.

The graveyard shows findings. It never decides drift. It uses the engine, the plain-language sentences and the fix proposals of `drift-detector-core`, and it uses the status words ALIVE, HAUNTED, DEAD and GHOST and the count label UNTRACED exactly as the product vocabulary defines them.

Out of scope: accounts, multi-user editing, languages other than Python, and LLM-judged behaviour.

## Glossary

- **Graveyard**: the HTML page, in its static or live form.
- **Static report**: the single HTML file that `revenant scan --format html` writes.
- **Live server**: the local server that `revenant graveyard` starts. It binds to 127.0.0.1 only.
- **Headstone**: the card that shows one finding. The card of an ALIVE finding is a headstone.
- **Resurrection**: the animation played when a finding changes to ALIVE. The grave opens and the headstone rises.
- **Reduced motion**: the reader's system setting `prefers-reduced-motion: reduce`.
- **Token**: a random value that the live server creates at each start and embeds in the page it serves.
- **Own origin**: the origin of the live server, `http://127.0.0.1:<port>` or `http://localhost:<port>`.
- **Content version**: a SHA-256 hash of the contents of every project file that the scan reads.
- **Finding, status, severity, hint, diff, fix proposal, UNTRACED**: as defined in `drift-detector-core`.

## Requirements

### Requirement 1: Status appearance

**User Story:** As a developer, I want each status to look like its meaning, so that I can read the graveyard at a glance.

#### Acceptance Criteria

1. THE Graveyard SHALL label each finding with its status word, ALIVE, HAUNTED, DEAD or GHOST, spelled exactly as the product vocabulary spells it.
2. THE Graveyard SHALL draw an ALIVE interface as an upright headstone.
3. WHILE a HAUNTED finding is shown, THE Graveyard SHALL flicker its ghost at 0.5 flickers per second for low severity, 1 for medium and 2 for high, and SHALL dip the ghost's opacity by 15%, 30% and 50% for those severities.
4. THE Graveyard SHALL draw a DEAD interface as a cracked headstone above an open grave.
5. THE Graveyard SHALL draw each GHOST finding as a spirit wandering at the edge of the page.
6. THE Graveyard SHALL use a night palette, with text at a contrast ratio of at least 4.5:1 against its background.
7. THE Graveyard SHALL change brightness only by smooth eased opacity transitions, and SHALL NOT flash the page or any element more than three times per second.

### Requirement 2: Resurrection

**User Story:** As a developer who has just applied a fix, I want to see the finding come back to life, so that I know the fix worked.

#### Acceptance Criteria

1. WHEN a finding changes to ALIVE after a fix or an edit, THE Graveyard SHALL play the resurrection animation, which lasts 0.8 seconds.
2. WHEN a finding changes to any status other than ALIVE, THE Graveyard SHALL play that status's animation and SHALL NOT play the resurrection animation.
3. IF a finding is already ALIVE when the page first loads, THEN THE Graveyard SHALL show it upright and SHALL NOT play the resurrection animation.

### Requirement 3: Header counts

**User Story:** As a developer, I want the totals in the header at a glance, so that I know how much drift there is.

#### Acceptance Criteria

1. THE Graveyard SHALL show in its header the number of ALIVE, HAUNTED, DEAD and GHOST findings.
2. WHEN one of these numbers changes, THE Graveyard SHALL animate the change from the old number to the new one.
3. THE Graveyard SHALL show the UNTRACED count in its own element, apart from the four status counts, labelled as a count of requirements and not as a status.
4. THE Graveyard SHALL list the UNTRACED requirement IDs next to the UNTRACED count, as the Markdown summary does.

### Requirement 4: Grouping, filtering and search

**User Story:** As a developer with many findings, I want to group, filter and search them, so that I can focus on one spec or one kind of drift.

#### Acceptance Criteria

1. THE Graveyard SHALL group findings by spec, then by requirement in numeric ID order, as the Markdown report does.
2. WITHIN each requirement group, THE Graveyard SHALL list HAUNTED, DEAD and GHOST findings before ALIVE findings.
3. THE Graveyard SHALL show ALIVE headstones by default, and SHALL offer a "Hide ALIVE" toggle that removes them from view.
4. THE Graveyard SHALL let the user filter findings by status and by spec.
5. WHEN the user types in the search box, THE Graveyard SHALL show only the findings whose subject, requirement IDs or file path contain the typed text, ignoring letter case.
6. THE Graveyard SHALL show how many findings match the current filters, search and toggle.

### Requirement 5: Detail panel

**User Story:** As a developer, I want the details of one finding and its two fix options side by side, so that I can choose which side is right.

#### Acceptance Criteria

1. WHEN the user selects a finding, THE Graveyard SHALL open a detail panel that shows its ID, status, severity, requirement IDs, spec location and code location.
2. THE detail panel SHALL show one plain-language sentence for each difference of a HAUNTED finding, using the same sentences as the Markdown report.
3. WHEN a HAUNTED finding is selected, THE detail panel SHALL show two diffs side by side: "Update spec", which changes `design.md`, and "Update code", which changes the source file.
4. WHEN a DEAD or GHOST finding is selected, THE detail panel SHALL show its one-line hint and SHALL show no diff.
5. WHEN a code diff renames a name or removes a parameter, THE detail panel SHALL show the note that comes with that diff.

### Requirement 6: Keyboard navigation

**User Story:** As a keyboard user, I want to move through the graveyard without a mouse, so that I can use every feature.

#### Acceptance Criteria

1. THE Graveyard SHALL move the selection between findings with the up and down arrow keys, and SHALL open the detail panel of the selected finding when the user presses Enter.
2. WHEN the detail panel is open, THE Graveyard SHALL close it when the user presses Escape, and SHALL return focus to the finding that opened it.
3. WHEN the user presses the `/` key, THE Graveyard SHALL move focus to the search box.
4. THE Graveyard SHALL show a visible focus indicator on every control, and SHALL give every control a text label that a screen reader can announce.

### Requirement 7: Reduced motion

**User Story:** As a user who is sensitive to motion, I want the graveyard without animation, so that I can read it comfortably.

#### Acceptance Criteria

1. WHILE the reader's system asks for reduced motion, THE Graveyard SHALL show every status in its still form, with no flicker, wandering or resurrection animation.
2. WHILE the reader's system asks for reduced motion, THE Graveyard SHALL show changes to the header counts at once, without animation.
3. THE Graveyard SHALL show each finding's status word in both modes, so that no information depends on motion alone.

### Requirement 8: Static HTML report

**User Story:** As a team that publishes its specs, I want one HTML file with the graveyard, so that I can host it anywhere without a server.

#### Acceptance Criteria

1. WHEN `revenant scan --format html` runs, THE CLI SHALL write one self-contained HTML document to standard output, with its styles, scripts and data inline.
2. THE static report SHALL make no network request when it is opened, and SHALL NOT load any script, style, font or image from another address or from a content delivery network.
3. THE static report SHALL show the same findings, counts and differences as the Markdown and JSON reports of the same scan.
4. THE static report SHALL show each diff with the `revenant fix` command that applies it, as plain text, and SHALL NOT contain fix buttons.
5. THE static report SHALL offer the interface of Requirements 1 to 7, except fixing and live updates.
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

1. WHEN the user presses "Update spec" or "Update code" on a HAUNTED finding, THE live server SHALL apply that fix in the same way as `revenant fix <finding-id> --direction spec|code --apply`.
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
2. THE Graveyard SHALL derive the starting position and timing of each animation from the finding ID, and not from random numbers or the clock, so that the same findings look the same each time they render.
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
2. WHEN the presenter clicks "Update spec" on a HAUNTED finding, THE finding SHALL show ALIVE in under 3 seconds from the click to the end of the 0.8-second resurrection animation.

### Requirement 16: Browser support

**User Story:** As a developer on any of the common browsers, I want the graveyard to work, so that the tool is usable without switching browsers.

#### Acceptance Criteria

1. THE Graveyard SHALL work in the latest stable versions of Google Chrome, Microsoft Edge and Mozilla Firefox.
2. THE README SHALL state that Safari is supported on a best-effort basis.

## Decisions

These answers to the eight open questions of the draft are final.

1. Token: yes. Fix requests are also refused when their Origin header is not the server's own origin (Requirements 10.2 and 10.3).
2. ALIVE headstones are shown by default, sorted after the problems, with a "Hide ALIVE" toggle (Requirements 4.2 and 4.3).
3. Flicker: 0.5, 1 and 2 flickers per second for low, medium and high severity, with the ghost's opacity dipping by 15%, 30% and 50%, eased (Requirements 1.3 and 1.7).
4. Timing: 3 seconds from the click to the end of the 0.8-second animation (Requirement 15.2). The design budgets about 2.2 seconds for the server's fix and re-scan.
5. Keeping current: the page polls every 2 seconds, pauses while the tab is hidden, and the server re-scans only on a change (Requirements 11.1 to 11.4).
6. Playwright uses the installed Edge locally, and downloads Chromium only in CI (Requirement 14.5).
7. Static file for GitHub Pages: a CI job regenerates `docs/` from the `haunted` branch on each push (Requirement 8.7).
8. Browsers: latest Chrome, Edge and Firefox are required; Safari is best-effort and stated in the README (Requirement 16).

Requirement 9.6 (Host header check) and Requirement 10.3 (Origin check) were added with the answers as protection against DNS rebinding and cross-site requests.

## Notes

- FastAPI and uvicorn (the `graveyard` extra) and Playwright (the `dev` extra) need a one-line justification in `tech.md` in the same change that adds them. None is added yet.
- Once the code exists, the Python parts of this feature carry `@implements("spec-graveyard/REQ-x")` tags, as `tech.md` requires.
- GitHub Pages must be enabled in the repository settings when the repository goes public (Requirement 8.7). This is a repository setting, not code.

# Design Document: spec-graveyard

## Overview

The graveyard draws a finished report. Python builds all the data and all the wording, and the browser only lays out and animates it. Both forms, the static file and the live page, use the same page template, the same data and the same JavaScript, so they cannot disagree about what a finding says.

The visual design follows the reference prototype at `reference/graveyard-prototype.html`. The port keeps the reference's layout, palette and motion, and changes the parts that the requirements changed (see the Decisions section of `requirements.md`).

```mermaid
flowchart LR
    E[engine.scan_project] --> R[Report<br/>with kind and requirement_titles]
    R --> S[page.render_static_page]
    R --> L[page.render_live_page]
    S --> F[revenant scan --format html]
    L --> V[server.create_app<br/>GET page, layout, report, POST fix]
    V --> X[fixes.applying + engine.scan_project]
```

The detection path stays as `drift-detector-core` defines it. The graveyard reads its report. In live mode it calls `apply_fix_plan` through the fix endpoint, the same function that `revenant fix --apply` calls.

## Architecture

### Package layout

| Module | Responsibility | Requirements |
| --- | --- | --- |
| `graveyard/page.py` | Builds the page data and fills the template, for both forms | 8.1 to 8.4, 9.2, 10.2, 11.1, 12.1, 12.3, 13.1 |
| `graveyard/versions.py` | Layout stamp for polling; content version for the fix check | 10.4, 11.3, 11.4 |
| `graveyard/server.py` | FastAPI app and local server; fix endpoint | 9.1, 9.2, 9.3, 9.5, 9.6, 10.1, 10.2 to 10.7 |
| `graveyard/assets/graveyard.html` | Template with placeholders for the data, CSS and JavaScript | 8.2 |
| `graveyard/assets/graveyard.css` | Night palette, stones, ectoplasm, wisps, drawer, reduced-motion rules | 1, 2, 7, 17, 18 |
| `graveyard/assets/graveyard.js` | Plots, signs, headline, tally, filters, search, keyboard, drawer, copy and live Resurrect | 2 to 6, 11, 17 to 19 |
| `cli.py` | `scan --format html` and `graveyard` commands | 8.1, 8.6, 9.1 to 9.5, 14.1 to 14.3 |

The Python modules of the graveyard are unchanged by the redesign. The page reads `kind` and `requirement_titles` from the report that `drift-detector-core` provides, so no new Python declaration is needed here.

Every Python module is tagged `@implements("spec-graveyard/REQ-x")` as the Interfaces section below says. The assets are not Python, so they carry their requirements in comments at the top of each file.

### Data sent to the page

`page.py` writes one JSON object into a `<script type="application/json" id="revenant-data">` element. The object holds:

- `report`: the Report as `model_dump(mode="json")`. Each finding has its `kind`, and the report has `requirement_titles` (Requirements 8.3, 17.4 and 18.1).
- `messages`: for each finding ID, the sentences that `describe_difference` gives for its differences. The Markdown report uses the same function (Requirement 5.2).
- `live`: `false` for the static form. `true` for the live form, with `version` and `token`.

The static object never contains a token, a timestamp or an absolute path (Requirement 12.3). JSON is compact, with `<`, `>`, `&`, U+2028 and U+2029 written as `\uXXXX`, so a subject containing `</script>` cannot end the element early.

### Template and assets

The template has three placeholders: the data, the CSS and the JavaScript. `page.py` replaces each one once. Assets are read with `importlib.resources`, so the wheel carries them. There are no external references, no CDN, no web font, no image file and no `url(` in the page. The reference's gradient fill for slabs is replaced by a plain fill colour for this reason. Inline SVG draws the stones, cracks, graves and the ectoplasm's base (Requirement 8.2). The SVG markup is set with `innerHTML` from fixed strings and carries no `xmlns` attribute, so the page contains no `http` text. Finding text goes through `textContent`.

## Page structure

- Moon: a fixed disc in the upper right, drawn with CSS (Requirement 1, palette).
- Fog: two blurred bands behind the plots, which drift slowly.
- Header: a brand line, the headline sentence (Requirement 19), the tally line (Requirement 3), and the toolbar.
- Toolbar: a search box with a label, a status select, a spec select, a "Hide alive" toggle with `aria-pressed` (Requirement 4.3), and a count in an `aria-live` paragraph (Requirement 4.6).
- Yard: a grid with two columns. The left column holds the plots. The right column, "Outside the fence", holds the wisps (Requirement 1.5).
- Plot: a row of stones (`plot-stones`), a ground strip, and a sign. The sign shows the requirement ID and its title from `requirement_titles` (Requirement 18.1).
- Stone: a `<button>` with an SVG outline chosen by kind (Requirement 17), the glyph, the name, and an accessible label that names the status word and the kind.
- Wisp: a `<button>` with an orb and the name, in the Outside the fence column.
- Tally: four status counts, each with a colour dot, and the UNTRACED count in its own element with its requirement IDs (Requirement 3.3 and 3.4).
- Drawer: a dialog panel, hidden until a finding is selected (Requirement 5).
- Toast: a live region for copy results and errors.

Each stone and wisp is a `<button>` with its status word, so no information depends on colour or motion (Requirement 7.3).

### Names

A name is set in a span with `overflow-wrap: normal` and `word-break: keep-all`. The script inserts `<wbr>` only after each underscore (Requirement 18.2), so a name breaks only at an underscore.

## Fixes found at scale (tasks 2.10 to 2.16)

A 91-finding report over three specs showed these problems. Each fix is built as follows.

- **Untraced disclosure (Requirements 3.5, 20.2).** The tally holds a button with `aria-expanded` and `aria-controls`. It opens a list whose items wrap (`overflow-wrap: anywhere`). The tally line does not use `nowrap`, so the page cannot scroll sideways.
- **No horizontal scroll (Requirement 20.1).** The plot row of each spec wraps (`flex-wrap`), so a plot with many stones wraps inside its section and never widens the page.
- **Spec sections (Requirement 4.1).** The yard holds one `section` per spec, in name order, headed by an `h2` with the spec name. Each section holds that spec's plots.
- **Plot order (Requirement 4.2).** Within a section, a plot's rank is its worst status (DEAD, then HAUNTED, then ALIVE). Ties go to the highest severity, then to the numeric requirement ID, so REQ-2 comes before REQ-10.
- **Fix command (Requirements 5.6, 20.3).** The command is a `code` element with `white-space: nowrap` and `overflow-x: auto`. It stays on one line, and a long one scrolls in its own box.
- **Headline nouns (Requirement 19.5).** The headline counts HAUNTED and DEAD findings by noun: findings of kind requirement are "requirements", and every other kind is "interfaces". GHOST keeps "wanders".
- **Status words (Requirement 1.1).** HAUNTED, DEAD and GHOST stones show their word in sentence case. An ALIVE stone's word is in the page but visually hidden (the `visually-hidden` class).
- **Name height (Requirement 18.4).** A name box has a height of two lines, so stones and signs align across plots.
- **Empty fence (Requirement 21).** With no GHOST finding, the fence column shows "No ghosts tonight.", and the yard's second column narrows.

## Motion

Motion is CSS keyframes on SVG parts and on pseudo-elements. JavaScript only adds and removes classes and sets the `--offset` property.

- Entrance: each stone settles in with a 0.7 s ease, delayed by its position in the list, so the plots appear one after another.
- Ectoplasm (HAUNTED): a rising glow over the stone. Its cycle is 2 s, 1 s or 0.5 s for low, medium or high severity (`--rate`), with `--dip` of 0.85, 0.70 or 0.50 at the midpoint (Requirement 1.3). The two glow layers run in antiphase, and each cycle's phase is `--offset * -rate` (Requirement 12.2).
- Wisp (GHOST): an orb that bobs on a 9 s loop, with its phase `--offset * -9s` (Requirement 1.5 and 12.2).
- Resurrection (live mode only): the ectoplasm rises and fades over 0.8 s, and the stone lifts (Requirement 2.1).
- Counts: JavaScript tweens each tally number over 0.4 s with `requestAnimationFrame` when it changes (Requirement 3.2).
- Drawer: a 0.42 s slide, which is removed under reduced motion.
- Reduced motion: a media query removes every animation and transition, and the script sets numbers at once when `prefers-reduced-motion: reduce` matches (Requirement 7).

No animation runs faster than 2 cycles per second (Requirement 1.7).

## Keyboard and focus

The stones and wisps are the focus stops. The script keeps one of them in the tab order (a roving `tabindex`). Up and down arrows move the selection through the visible stones and wisps in page order. Enter or Space open the drawer, because the controls are native buttons (Requirement 6.1). Escape closes the drawer and returns focus to the element that opened it (Requirement 6.2). `/` focuses the search box when no text field has focus (Requirement 6.3). A 3 px outline marks `:focus-visible` on every control (Requirement 6.4).

## Detail drawer

The drawer shows, in order: the status and severity, the finding ID as a heading, the requirement IDs and the spec, then:

- "What drifted": one sentence per difference, from `messages` (Requirement 5.2). Not shown for ALIVE findings.
- "What to do": the hint, for DEAD and GHOST findings (Requirement 5.4).
- "Where": the spec location and the code location, as file and line.
- "Bring it back" (HAUNTED only): two choices, "Update code" and "Update spec". The chosen direction's diff is shown in a `<pre>`, with its notes under it (Requirements 5.3 and 5.5). The default choice is "Update code".

The actions depend on the form:

- Static form: "Copy command" copies `revenant fix <id> --direction <d> --apply`, and "Copy diff" copies the diff text. Both use the clipboard, and the toast reports the result (Requirement 8.4). The static form has no button that applies a fix.
- Live form: "Resurrect" posts to `/api/fix` with the direction, the finding ID, the version and the token. On success the page takes the returned report, and, if the finding is now ALIVE, plays the resurrection on its stone (Requirements 2.1 and 10.1). A 409 response tells the reader that the files changed and asks them to refresh. Any other error shows its message in the toast.

## Live server

### Routes

| Route | Use | Checks |
| --- | --- | --- |
| `GET /` | The live page, with a fresh scan and the token | Host |
| `GET /api/layout` | `{"stamp": ...}` for polling | Host |
| `GET /api/report` | `{"version": ..., "report": ...}` after a change | Host |
| `POST /api/fix` | Applies one fix; body `{"finding_id", "direction", "version"}` | Host, Origin, token, version |

Checks run in that order, and the first failure answers with its status and changes nothing. The Host check is a middleware on every route (Requirement 9.6). The Origin check applies only when an Origin header is present, and it accepts exactly `http://127.0.0.1:<port>` and `http://localhost:<port>` (Requirement 10.3). The token is compared in constant time with `secrets.compare_digest` against the header `X-Revenant-Token` (Requirement 10.2). A version that differs from the content version of a new scan returns 409 (Requirement 10.4). The request never supplies a path, and only the findings of the current scan are accepted (Requirement 10.5).

### Polling

While the tab is visible, the page asks `/api/layout` every 2 s (Requirement 11.1). When the tab is hidden, the page stops, and asks once when it becomes visible (Requirement 11.2). When the stamp changed, the page asks `/api/report` (Requirement 11.3). A stamp is the sorted list of relative paths, sizes and modification times of the files that the scan reads, hashed with SHA-256 (Requirement 11.4). A scan that reports errors shows only the errors (Requirement 11.6).

### Fix budget

A fix request does one content hash, one scan, one `apply_fix_plan` and one more scan. The target is about 2.2 s, so the click-to-ALIVE time stays under 3 s with the 0.8 s animation (Requirement 15.2). The fix response includes the new report, so the page does not wait for the next poll (Requirement 10.6).

### Starting the server

`serve` checks that the port is free by binding a socket to `127.0.0.1` first. If the bind fails, it prints the conflict to standard error and exits with 2 (Requirement 9.3). It prints the page address to standard error, then starts uvicorn on `127.0.0.1` only (Requirements 9.1 and 9.2). The token is `secrets.token_urlsafe(32)`, created at each start.

## Interfaces

These blocks follow the format Revenant parses, so `revenant scan` at the repository root can check them. Until each piece is implemented and tagged, its declarations are expected to be DEAD.

Static page.

Implements: REQ-8.2, REQ-8.3, REQ-12.1, REQ-12.3

```python
def render_static_page(report: Report) -> str: ...
```

The other requirements of the static form are carried by the code that implements them: REQ-8.1 and REQ-13.1 by the `scan --format html` command (task 1.3), and REQ-8.4 by the drawer (task 2.5). Their declarations are added when those tasks land.

Static and live pages.

Implements: REQ-9.2, REQ-10.2, REQ-11.1

```python
def render_live_page(report: Report, token: str, content_version: str) -> str: ...
```

Polling stamp and content version.

Implements: REQ-11.3, REQ-11.4

```python
def layout_stamp(project_root: Path) -> str: ...
```

Implements: REQ-10.4

```python
def content_version(project_root: Path) -> str: ...
```

Local server.

Implements: REQ-9.6, REQ-10.2, REQ-10.3

```python
def create_app(project_root: Path, port: int, token: str) -> FastAPI: ...
```

Implements: REQ-10.6

```python
class LiveFixResult(BaseModel):
    status: int
    message: str
    version: str
    report: Report | None = None
    messages: dict[str, list[str]] = {}
```

Implements: REQ-10.1, REQ-10.4, REQ-10.5, REQ-10.6, REQ-10.7

```python
def live_fix(project_root: Path, finding_id: str, direction: Direction, seen_version: str) -> LiveFixResult: ...
```

Implements: REQ-9.1, REQ-9.2, REQ-9.3, REQ-9.5

```python
def serve(project_root: Path, port: int) -> None: ...
```

## Dependencies

- `graveyard` extra: `fastapi` and `uvicorn`. Both are needed only by `graveyard/server.py`, which the CLI imports when `revenant graveyard` runs. The core package never imports them (Requirement 14.1).
- `dev` extra: `playwright`, for the browser tests. The browser tests drive the installed Edge through `channel="msedge"`, and CI downloads Chromium (Requirement 14.5). Already added in task 2.1.
- `tech.md` says that `fastapi` is for the demo and dev only and that the package does not depend on it. When the extra is added, that line changes to say that the `graveyard` extra is optional. Each new dependency gets its one-line justification in `tech.md` in the same change that adds it.

## Error handling

- A missing `graveyard` extra prints the install command and exits 2 (Requirement 14.3).
- A busy port exits 2 with the conflict message and does not pick another port (Requirement 9.3).
- Scan errors show in an Errors section of the page, and the findings are not shown (Requirement 11.6).
- A stale version returns 409, and the page tells the reader that the files changed.
- A refused fix (token, Origin, Host) returns 403 and changes nothing.
- A clipboard failure in the static drawer shows a toast that says the copy did not work. The text is still visible on the page.

## Testing strategy

Python tests run in the normal suite:

- `page.py`: byte-identical output for the same report; no `http`, `https`, `//`, `url(`, `src=` or `href=` in the rendered page; the JSON escaping of `</script>`; no token in the static page; sentences equal to the Markdown sentences; 200 findings under 300 KB (Requirements 8.2, 12.1, 12.3, 13.1).
- `versions.py`: the stamp changes when a file's mtime changes; the content version changes only when content changes (Requirements 10.4, 11.3, 11.4).
- `server.py` with `fastapi.testclient.TestClient`: a bad Host gives 403; a foreign Origin gives 403; a missing or wrong token gives 403; a stale version gives 409; a HAUNTED fix changes the file and returns ALIVE; a non-HAUNTED finding gives 400; the request body's path is ignored (Requirements 9.6, 10.1 to 10.7).
- `serve`: monkeypatched `uvicorn.run` receives `host="127.0.0.1"`; a busy port exits 2 (Requirements 9.1, 9.3).
- CLI through `CliRunner`: `scan --format html` starts with `<!doctype html>` and exits as Requirement 13 says; `graveyard` without the extra prints the install command and exits 2 (Requirements 14.1 to 14.3).

Browser tests carry the `browser` marker and run from the `dev` extra with `pytest -m browser`. They drive the static page in Edge and check:

- the stone shape of each kind, and the status word of each status (Requirements 1.1, 17.1 to 17.3);
- the ectoplasm period and opacity dip for each severity, and that no animation is faster than two cycles per second (Requirements 1.3, 1.7);
- the palette and the 4.5:1 contrast of every text element (Requirement 1.6);
- the FNV-1a phase of each ectoplasm and wisp (Requirement 12.2);
- plots, signs and titles, the order inside a plot, the headline and the tally (Requirements 3, 4.1, 4.2, 18, 19);
- the filters, the search, the toggle and the count (Requirement 4);
- the drawer: messages, the choice and its diff, the hint and no diff for DEAD and GHOST, and the copy buttons with no apply button (Requirements 5 and 8.4);
- keyboard use, focus return and the `/` key (Requirement 6);
- reduced motion, emulated: no animation runs, counts change at once, status words stay visible (Requirement 7);
- live Resurrect against a stubbed fix endpoint, with the rescanned result and the resurrection on the stone (Requirements 2.1 and 10.1).

## Extension points

- The page reads only the Report, so a later report format needs no change here.
- The live server reuses `apply_fix_plan` and `scan_project`, so a later CLI feature that uses them gets the same safety checks.

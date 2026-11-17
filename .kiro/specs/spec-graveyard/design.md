# Design Document: spec-graveyard

## Overview

The graveyard draws a finished report. Python builds all the data and all the wording, and the browser only lays out and animates it. Both forms, the static file and the live page, use the same page template, the same data and the same JavaScript, so they cannot disagree about what a finding says.

```mermaid
flowchart LR
    E[engine.scan_project] --> R[Report]
    R --> S[page.render_static_page]
    R --> L[page.render_live_page]
    S --> F[revenant scan --format html]
    L --> V[server.create_app<br/>GET page, layout, report, POST fix]
    V --> X[fixes.applying + engine.scan_project]
```

The detection path stays as `drift-detector-core` defines it. The graveyard only reads its report, and it calls `apply_fix_plan` for the fix button, the same function that `revenant fix --apply` calls.

## Architecture

### Package layout

| Module | Responsibility | Requirements |
| --- | --- | --- |
| `graveyard/page.py` | Builds the page data and fills the template, for both forms | 8.1 to 8.4, 9.2, 10.2, 11.1, 12.1, 12.3, 13.1 |
| `graveyard/versions.py` | Layout stamp for polling; content version for the fix check | 10.4, 11.3, 11.4 |
| `graveyard/server.py` | FastAPI app and local server; fix endpoint | 9.1, 9.2, 9.3, 9.5, 9.6, 10.1, 10.2 to 10.7 |
| `graveyard/assets/graveyard.html` | Template with placeholders for the data, CSS and JavaScript | 8.2 |
| `graveyard/assets/graveyard.css` | Night palette, animations, reduced-motion rules | 1, 2, 7 |
| `graveyard/assets/graveyard.js` | Layout, filters, search, keyboard, detail panel, polling | 3 to 6, 11 |
| `cli.py` | `scan --format html` and `graveyard` commands | 8.1, 8.6, 9.1 to 9.5, 14.1 to 14.3 |

Every Python module is tagged `@implements("spec-graveyard/REQ-x")` as the Interfaces section below says. The assets are not Python, so they carry their requirements in comments at the top of each file.

### Data sent to the page

`page.py` writes one JSON object into a `<script type="application/json" id="revenant-data">` element. The object holds:

- `report`: the Report as `model_dump(mode="json")`, so the static and live forms show the same findings, counts and errors (Requirement 8.3).
- `messages`: for each finding ID, the sentences that `report.wording.describe_difference` gives for its differences. The Markdown report uses the same function, so the sentences match (Requirement 5.2).
- `live`: `false` for the static form. `true` for the live form, with `version` (the content version of the scan) and `token`.

The static object never contains a token, a timestamp or an absolute path (Requirement 12.3). JSON is written compact, with `<`, `>`, `&`, U+2028 and U+2029 escaped as `\uXXXX`, so a subject containing `</script>` cannot end the element early.

### Template and assets

The template has four placeholders: the data, the CSS, the JavaScript and nothing else. `page.py` replaces each one once. Assets are read with `importlib.resources`, so the wheel carries them. There are no external references, no CDN, no web font, and no image file. Inline SVG draws the headstones, cracks, graves and ghosts (Requirement 8.2).

### Page structure

- `<header>`: the title, four status counts, and the UNTRACED count in its own element with its requirement IDs (Requirement 3).
- Toolbar: a search box with a label, a status select, a spec select, and a "Hide ALIVE" toggle button with `aria-pressed`, plus a match count in an `aria-live` paragraph (Requirements 4.3 to 4.6).
- `<main>`: one section per spec, one sub-section per requirement in numeric order, and a final Ghosts section, as in the Markdown report. Within a requirement, HAUNTED and DEAD headstones come before ALIVE ones (Requirement 4.2). A finding with several requirement IDs appears under its first, as in Markdown.
- `<aside role="dialog">`: the detail panel, hidden until a finding is selected (Requirement 5).

Each headstone is a `<button>` with its status word as visible text, so no information depends on colour or motion (Requirement 7.3).

### Animations

Animations are CSS keyframes on the SVG parts, and JavaScript only adds and removes classes.

- Flicker: `.ghost` in a HAUNTED headstone uses one keyframe set with `ease-in-out`. The period is 2 s, 1 s or 0.5 s for low, medium and high severity, which gives 0.5, 1 and 2 flickers per second. The opacity dips to 0.85, 0.70 or 0.50 and comes back (Requirement 1.3). No keyframe changes faster than the flicker itself, so nothing flashes (Requirement 1.7).
- Resurrection: `.resurrect` runs a 0.8 s `ease-out` animation in which the grave lid opens and the stone rises. It is added only when a finding changes to ALIVE after the first load (Requirements 2.1 and 2.3).
- Wandering: a GHOST headstone moves along the page edges on a 24 s loop. Its start offset comes from `(FNV-1a hash of the finding ID) mod 1000` divided by 1000, computed in JavaScript, so the same ID always starts at the same place (Requirement 12.2).
- Header counts: JavaScript tweens each number over 0.4 s with `requestAnimationFrame` (Requirement 3.2).
- Reduced motion: a media query removes every animation and transition, and JavaScript sets the counts at once when `prefers-reduced-motion: reduce` matches (Requirement 7).

### Keyboard and focus

A roving `tabindex` keeps one headstone in the tab order. Up and down arrows move the selection through the visible headstones. Enter or Space opens the detail panel. Escape closes it and returns focus to the headstone (Requirements 6.1 and 6.2). `/` focuses the search box when no text field has focus (Requirement 6.3). A 3 px outline marks `:focus-visible` on every control (Requirement 6.4).

### Detail panel

The panel shows the finding ID, status word, severity, requirement IDs, both locations and the sentences. For a HAUNTED finding it shows two `<pre>` diffs side by side, labelled "Update spec" (direction `spec`) and "Update code" (direction `code`), with each proposal's notes under it. A DEAD or GHOST finding shows its hint instead, with no diff (Requirements 5.3 and 5.4).

Static form: under each diff, the text `revenant fix <id> --direction <d> --apply` in a `<code>` element, with no button (Requirement 8.4).
Live form: a button for each direction (Requirement 10.1).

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

The other requirements of the static form are carried by the code that implements them: REQ-8.1 and REQ-13.1 by the `scan --format html` command (task 1.3), and REQ-8.4 by the detail panel (task 2.4). Their declarations are added when those tasks land.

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
- `dev` extra: `playwright`, for the browser tests. The browser tests drive the installed Edge through `channel="msedge"`, and CI downloads Chromium (Requirement 14.5).
- `tech.md` says that `fastapi` is for the demo and dev only and that the package does not depend on it. When the extra is added, that line changes to say that the `graveyard` extra is optional. Each new dependency gets its one-line justification in `tech.md` in the same change that adds it.

## Error handling

- A missing `graveyard` extra prints the install command and exits 2 (Requirement 14.3).
- A busy port exits 2 with the conflict message and does not pick another port (Requirement 9.3).
- Scan errors show in the page's Errors section, and the findings are not shown (Requirement 11.6).
- A stale version returns 409, and the page refreshes and shows that the files changed.
- A refused fix (token, Origin, Host) returns 403 and changes nothing.

## Testing strategy

Python tests run in the normal suite:

- `page.py`: byte-identical output for the same report; no `http`, `https`, `//` references in `src`, `href` or `url(` apart from the SVG namespace; the JSON escaping of `</script>`; no token in the static page; sentences equal to the Markdown sentences; 200 findings under 300 KB (Requirements 8.2, 12.1, 12.3, 13.1).
- `versions.py`: the stamp changes when a file's mtime changes; the content version changes only when content changes (Requirements 10.4, 11.3, 11.4).
- `server.py` with `fastapi.testclient.TestClient`: a bad Host gives 403; a foreign Origin gives 403; a missing or wrong token gives 403; a stale version gives 409; a HAUNTED fix changes the file and returns ALIVE; a non-HAUNTED finding gives 400; the request body's path is ignored (Requirements 9.6, 10.1 to 10.7).
- `serve`: monkeypatched `uvicorn.run` receives `host="127.0.0.1"`; a busy port exits 2 (Requirements 9.1, 9.3).
- CLI through `CliRunner`: `scan --format html` starts with `<!doctype html>` and exits as Requirement 13 says; `graveyard` without the extra prints the install command and exits 2 (Requirements 14.1 to 14.3).

Browser tests run from the `dev` extra with `pytest -m browser`. They check keyboard navigation, the hide toggle, search, the detail panel, reduced motion (emulated), polling pause (emulated visibility), and the resurrection timing on a copy of the haunted example (Requirements 4 to 7, 11.2 and 15.2).

## Extension points

- The page reads only the Report, so a later report format needs no change here.
- The live server reuses `apply_fix_plan` and `scan_project`, so a later CLI feature that uses them gets the same safety checks.

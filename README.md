# Revenant

[![CI](https://github.com/vn2065/revenant/actions/workflows/ci.yml/badge.svg)](https://github.com/vn2065/revenant/actions/workflows/ci.yml)

[Watch the trailer](https://youtu.be/WsCetKpXAdo) · [Live demo](https://vn2065.github.io/revenant/)

![The graveyard of the seeded demo project: two haunted stones, one dead stone and one ghost outside the fence](docs/graveyard.png)

**Living specs for Kiro.** Your specs died. Revenant brings them back.

AI agents treat a Kiro spec as the truth. But specs drift: a teammate edits the code, a vibe-mode change lands, nobody touches `design.md`, and the next agent faithfully rebuilds the past. Revenant finds every place where your Kiro spec and your Python code disagree, shows it as a graveyard, and fixes it in either direction with one click.

**Live demo (no install):** the graveyard of the seeded demo project is published with GitHub Pages from [`docs/index.html`](docs/index.html), and Revenant's own graveyard from [`docs/revenant.html`](docs/revenant.html).

## What it does

| Status | Meaning |
| --- | --- |
| **ALIVE** | The interface in `design.md` matches the code. |
| **HAUNTED** | They disagree: a renamed parameter, a changed default, a field whose type moved. |
| **DEAD** | The spec promises an interface that no code implements. |
| **GHOST** | Code claims a requirement that no spec defines. |

For every HAUNTED finding Revenant offers two verified fixes: **update the code** (the spec is right) or **update the spec** (the code is right). Each fix is checked before it is offered, by re-reading the patched text.

Detection is deterministic. No LLM decides whether drift exists, so the same files always give byte-identical reports, a scan takes about a third of a second, and the exit code can fail a CI build.

### Design by Contract, resurrected

In 1986 Eiffel made specifications executable. Revenant brings that idea back to everyday practice: tie a contract to an acceptance criterion, and a broken guarantee fails loudly, by name.

```python
from revenant.runtime import ensures, implements

@implements("candy-ledger/REQ-3.1")
@ensures("candy-ledger/REQ-3.1", lambda result, **_: result.count >= 0)
def eat_candy(name: str, amount: int = 1) -> CandyItem:
    ...
```

```
ContractViolation: candy-ledger/REQ-3.1 (postcondition of eat_candy): WHEN candy is eaten,
THE ledger SHALL reduce the count of that item by the amount given, and SHALL never reduce it below zero.
```

The criterion text is read from `requirements.md` only when a contract fails, so it is never copied into the code. The graveyard marks enforced requirements with a seal.

## Quick start

Requires Python 3.11 or later.

```bash
git clone https://github.com/vn2065/revenant && cd revenant
pip install -e ".[graveyard]"        # the core needs only pydantic and typer; the extra adds the live graveyard

revenant scan path/to/project          # Markdown report; exit 0 clean, 1 drift, 2 tool error
revenant scan . --format json          # for tools
revenant scan . --format html > graveyard.html   # one self-contained static page
revenant fix <finding-id> --direction code --apply   # or --direction spec
revenant graveyard path/to/project     # live graveyard on http://127.0.0.1:8666, follows your edits
```

### Kiro's agent (MCP)

`revenant mcp` serves two tools over stdio: `revenant_scan(path)` returns the JSON report, and `revenant_fix(finding_id, direction, apply, path)` returns the diff and writes it only when `apply` is true. Install the extra with `pip install -e ".[mcp]"`.

This repository's `.kiro/settings/mcp.json` starts the server from `.venv\Scripts\revenant.exe`, relative to the project folder. Kiro auto-approves `revenant_scan` only, so it asks before each `revenant_fix`.

### Linking code to the spec

Revenant reads Kiro's own spec format. Requirement IDs come from Kiro's numbering (`Requirement 3`, criterion 1 → `REQ-3.1`). `design.md` declares interfaces under `## Interfaces`, each Python block preceded by `Implements: REQ-x`. Code is linked with a decorator or a comment:

```python
@implements("candy-ledger/REQ-3.1")     # or: # spec: candy-ledger/REQ-3.1
def eat_candy(...): ...
```

### Try the demo

The `haunted` branch seeds one drift of each kind into `examples/candy_ledger`:

```bash
git switch haunted
revenant graveyard examples/candy_ledger
```

Open the page, click the glowing `eat_candy` stone, choose **Update spec**, and press **Resurrect**.

## Built with Kiro

Revenant was built spec-first in Kiro, and it watches its own specs: `revenant scan .` on this repository reports every interface ALIVE.

- **5 specs** in `.kiro/specs`: `drift-detector-core` (22 requirements), `spec-graveyard` (21), `contracts` (8), `mcp-server` (7) and `drift-detector-hardening` (4, planned work).
- **5 steering docs** in `.kiro/steering`: product, tech, structure, examples (protects the seeded drift from being "fixed"), and a progress-and-decisions log that every session reads first.
- **1 agent hook**: `revenant-scan-on-save` runs Revenant on every save of a Python or spec file.
- **1,594 tests**, with warnings treated as errors: unit, property-based (Hypothesis) and browser tests (Playwright).

The final pieces (the live server's fix endpoint, polling and timing test, and the `contracts` spec) were built with Claude after the Kiro hackathon credits ran out, following the same specs, steering docs and task lists.

## Inside Kiro, it would take no setup

Today Revenant needs `Implements:` lines and tags. Kiro already writes both the spec and the code, so as a Kiro feature it could write them itself, and show each requirement's status in the Specs panel.

## Limits

- Python code only, and specs in Kiro's format.
- Drift is checked on signatures and data models, not on behaviour.
- The graveyard's browser tests run in Edge (locally) and Chromium (CI). Firefox and Safari are best-effort and untested.

## License

MIT. See [LICENSE](LICENSE).

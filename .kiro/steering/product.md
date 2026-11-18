---
inclusion: always
---

# Product: Revenant

Revenant: living specs for Kiro.

## Problem

Kiro specs (`requirements.md`, `design.md`) drift out of sync with the code within days. Edits made in vibe mode, by hand, or by teammates are not reflected back into the spec, so specs quietly become fiction.

## Solution

Revenant continuously detects drift between a Kiro spec and the code, and offers a fix in either direction: patch the spec to match the code, or patch the code to match the spec.

## Theme

Revenant resurrects Design by Contract (Bertrand Meyer, Eiffel, 1986) as an everyday practice. Do not claim Eiffel itself is dead.

## Spec tags

A spec tag links code to one or more requirements.

- Main form: the decorator `@implements("REQ-1.2")`, from a tiny Revenant runtime module. It accepts multiple IDs: `@implements("REQ-1.2", "REQ-3.1")`.
- Fallback: a `# spec: REQ-1.2` comment directly above a `def` or `class`, or directly above its first decorator. Only decorator lines may come between the comment and the `def` or `class`; a blank line or other code breaks the link. One comment may list several IDs separated by commas. A `# spec:` comment at the end of a `def` or `class` line, including the first line of a multi-line signature, is also a tag of that definition. At the end of any other code line it is not a tag, and the scan warns about it.

Requirement IDs match `REQ-\d+(\.\d+)*`, for example `REQ-1`, `REQ-1.2` and `REQ-1.2.3`. They are derived from the numbering in `requirements.md`, so every spec has a `REQ-1`. A qualified ID names the spec folder before a `/`, for example `candy-ledger/REQ-1.2`. An unqualified ID works only when exactly one spec defines it.

## Vocabulary

Use these terms consistently in the UI, logs and docs. Do not swap in synonyms such as "stale", "outdated" or "orphaned".

| Term | Applies to | Meaning |
| --- | --- | --- |
| ALIVE | Interface or requirement | In sync: an interface whose linked code matches it, or a requirement without interfaces that a spec tag names. |
| HAUNTED | Interface | Drifting: the linked code differs from the interface declared in `design.md`. |
| DEAD | Interface | An interface declared in `design.md` with no linked code. |
| GHOST | Code | Code with a spec tag but no matching requirement. |

UNTRACED is a count in the report summary, not a status. It counts the requirements that have no interface declarations and no spec tag naming them or their acceptance criteria, and the summary lists their IDs. UNTRACED never causes a failing exit code.

The UI shows status words in sentence case; reports and logs use the uppercase terms.

## Users

Developers using Kiro spec-driven development on real codebases.

## Non-goals for v1

- LLM-judged behavioural or intent drift.
- Languages other than Python.
- Multi-repo or team features.

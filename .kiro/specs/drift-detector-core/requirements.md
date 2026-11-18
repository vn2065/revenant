# Requirements Document

## Introduction

drift-detector-core is the core of Revenant (living specs for Kiro). Given a project with Kiro specs under `.kiro/specs/*/` and Python source code, it detects deterministically, without an LLM, where the code has drifted from the spec. It reports each finding as ALIVE, HAUNTED, DEAD or GHOST, counts UNTRACED requirements in the summary, and proposes a fix in both directions for each HAUNTED finding: patch the spec to match the code, or patch the code to match the spec.

This spec also covers the runtime module that provides the `@implements` tag, and the demo target `examples/candy_ledger/` with drift seeded on a `haunted` branch.

Out of scope (later specs; the design leaves extension points for them): turning EARS acceptance criteria into runtime contracts, the Spec Graveyard UI, a Kiro Crew App with a heartbeat monitor, a Kiro Power package, a CI GitHub Action, and languages other than Python. The scan benchmark, rendering spec markdown, a committed JSON Schema file and cross-OS identical output are in the spec `drift-detector-hardening`.

## Glossary

- **Project**: the directory passed to `revenant scan` (default: the current directory).
- **Spec**: a folder `.kiro/specs/<spec-name>/` in the project that contains `requirements.md` and optionally `design.md`.
- **Requirement ID**: `REQ-N` for requirement N of a spec, `REQ-N.M` for its acceptance criterion M. A qualified ID, `<spec-name>/REQ-N.M` (for example `candy-ledger/REQ-1.2`), also names the spec.
- **Interface declaration**: a function, class, method or model declared in a Python code block in the `## Interfaces` section of `design.md`.
- **Model**: a class that subclasses `BaseModel` or is decorated with `@dataclass`.
- **Spec tag**: a decorator `@implements(...)` or a comment `# spec: ...` that links a code element to requirement IDs.
- **Code element**: a function, method or class in the project's Python source.
- **Finding**: one result of a scan, with a status of ALIVE, HAUNTED, DEAD or GHOST (defined in product.md).
- **UNTRACED**: a requirement with no interface declarations and no spec tag naming it or its acceptance criteria. UNTRACED is a count in the report summary, not a status or a finding.
- **Fix proposal**: a unified diff for one HAUNTED finding, in direction `spec` (patches `design.md`) or `code` (patches the source file).
- **Hint**: a one-line plain-text suggestion of the next step, attached to DEAD and GHOST findings instead of a diff.
- **Warning**: a note that changes neither the findings nor the exit code, such as a `# spec:` comment that no definition attaches to (Requirement 19).
- **Spec Parser, Code Scanner, Drift Detector, Fix Generator, Reporter, CLI, Runtime Module**: the parts of Revenant named in the criteria below.

## Requirements

### Requirement 1: Find specs and derive requirement IDs

**User Story:** As a developer using Kiro specs, I want every requirement to get a stable ID derived from its numbering, so that code can point at the exact requirement it implements.

#### Acceptance Criteria

1. WHEN a scan starts, THE Spec Parser SHALL treat each direct subfolder of `<project>/.kiro/specs/` that contains a `requirements.md` as a spec named after the folder.
2. WHEN the Spec Parser reads a `requirements.md`, THE Spec Parser SHALL assign `REQ-N` to each heading `### Requirement N` (optionally followed by `: <title>`), and `REQ-N.M` to the item numbered M in the numbered list under that requirement's `#### Acceptance Criteria` heading.
3. THE Spec Parser SHALL take N and M from the numbers written in the file, so that deleting a requirement or criterion does not change the IDs of the others.
4. THE Spec Parser SHALL record each requirement's title, user story and criteria text, with the file and line where each is defined.
5. IF two requirements, or two criteria of one requirement, have the same number, THEN THE Spec Parser SHALL report a parse error naming the file and both lines.
6. IF the project has no `.kiro/specs/` folder, or the folder contains no spec, THEN THE CLI SHALL report a tool error.

### Requirement 2: Read interface declarations from design.md

**User Story:** As a developer, I want the signatures and models declared in design.md read exactly, so that Revenant can compare them with the code.

#### Acceptance Criteria

1. WHEN a spec contains `design.md`, THE Spec Parser SHALL read every fenced code block tagged `python` in its `## Interfaces` section, which runs until the next `## ` heading.
2. THE Spec Parser SHALL link each block to the requirement IDs, in the same spec, on the `Implements:` line before it, ignoring blank lines in between.
3. WHEN an `Implements:` line lists several IDs separated by commas, THE Spec Parser SHALL link the block to all of them.
4. THE Spec Parser SHALL parse each block with `ast` and record as interface declarations every top-level function, every top-level class and every method of those classes, each with its line in `design.md`.
5. WHEN a declared class is a model, THE Spec Parser SHALL record its fields as described in Requirement 7.
6. IF an `Implements:` line is not followed by a `python` block, a `python` block in `## Interfaces` has no `Implements:` line, or an `Implements:` line contains a malformed ID or an ID that the spec's `requirements.md` does not define, THEN THE Spec Parser SHALL report a parse error with the file and line.
7. IF a block is not valid Python, THEN THE Spec Parser SHALL report a parse error with the `design.md` line where the error occurs.
8. WHEN a spec has no `design.md`, or its `design.md` has no `## Interfaces` section, THE Spec Parser SHALL treat the spec as having no interface declarations.

### Requirement 3: Tag code with requirement IDs

**User Story:** As a developer, I want to tag a function or class with the requirements it implements, using a decorator or a comment, so that Revenant can link code to the spec without changing how the code runs.

#### Acceptance Criteria

1. THE Runtime Module SHALL provide a decorator `implements` that takes one or more requirement IDs, plain or qualified, as string arguments.
2. THE `implements` decorator SHALL return the object it decorates, not a wrapper, so that its behaviour and signature are unchanged and frameworks such as FastAPI see the original function.
3. IF `implements` is called with no IDs or with a malformed ID, THEN THE Runtime Module SHALL raise `ValueError` when the decorator is applied.
4. THE Runtime Module SHALL import only the Python standard library.
5. WHEN a function or class has an `implements` decorator, whether imported directly, under an alias, or used through its module, THE Code Scanner SHALL link the element to the IDs given as its arguments.
6. WHEN a comment `# spec:` whose text contains `REQ-` sits directly above a `def` or `class` line, or directly above its first decorator, THE Code Scanner SHALL treat it as a tag and link the element to the comma-separated IDs it lists.
7. WHEN anything other than decorator lines, including a blank line, comes between a `# spec:` comment and the `def` or `class` line, THE Code Scanner SHALL NOT link the comment to that definition.
8. WHEN an element carries both tag forms, THE Code Scanner SHALL link it to the IDs from both.
9. WHEN a tag gives a qualified ID `<spec-name>/REQ-x`, THE Code Scanner SHALL resolve it only within that spec.
10. WHEN a tag gives an unqualified ID, THE Code Scanner SHALL resolve it to the one spec that defines it.
11. IF an unqualified ID is defined by more than one spec, THEN THE Code Scanner SHALL report a parse error naming the tag's file and line and the specs that define the ID.
12. IF a decorator argument is not a string literal, or a tag contains a malformed ID, THEN THE Code Scanner SHALL report a parse error with the file and line.
13. WHEN a comment `# spec:` whose text contains `REQ-` sits at the end of a `def` or `class` line, including the first line of a multi-line signature, THE Code Scanner SHALL treat it as a tag of that definition and link the element to the comma-separated IDs it lists.
14. WHEN a comment `# spec:` whose text contains `REQ-` sits at the end of any other code line, THE Code Scanner SHALL NOT treat it as a tag, and SHALL report a warning (Requirement 19.6).

### Requirement 4: Scan Python code without running it

**User Story:** As a developer, I want Revenant to read my Python code statically, so that scans are safe, fast and deterministic.

#### Acceptance Criteria

1. WHEN a scan runs, THE Code Scanner SHALL read every `.py` file under the project, except files in hidden directories (names starting with `.`), `__pycache__`, `venv`, `node_modules`, `build`, `dist` and `site-packages`.
2. THE Code Scanner SHALL skip any subdirectory of the project that contains its own `.kiro/specs/` folder, because it is a separate project.
3. THE Code Scanner SHALL parse code with the standard library `ast` module, read comments with `tokenize`, and never import or run scanned code.
4. WHEN a function or method is tagged, or belongs to a tagged class, THE Code Scanner SHALL extract its name, its parameters in order (name, kind, default and annotation), its return annotation, and its file and line.
5. WHEN a tagged class is a model, THE Code Scanner SHALL extract its fields as described in Requirement 7.
6. IF a Python file that contains `REQ-` cannot be decoded or parsed, THEN THE Code Scanner SHALL report a parse error with the file and line.
7. WHEN a Python file's bytes do not contain `REQ-`, THE Code Scanner SHALL skip the file without decoding or parsing it, because every spec tag contains that text (decorator arguments are string literals, and `# spec:` comments must contain `REQ-`).

### Requirement 5: Pair interface declarations with code

**User Story:** As a developer, I want each interface declaration matched with the code that implements it, even when a name has drifted, so that differences are reported against the right code.

#### Acceptance Criteria

1. THE Drift Detector SHALL consider a declaration and a code element for pairing only when one of the element's tag references covers one of the declaration's requirement IDs in the same spec (criteria 6 and 7), and both are the same kind: a top-level function or a class.
2. WHEN a candidate declaration and code element have the same name, THE Drift Detector SHALL pair them.
3. WHEN, after pairing by name, an unpaired declaration has exactly one unpaired candidate element of the same kind, and that element has no other unpaired candidate declaration, THE Drift Detector SHALL pair them and report the name difference as drift.
4. THE Drift Detector SHALL pair the methods declared in a class with the methods of the paired code class by name.
5. THE Drift Detector SHALL produce the same pairing for the same input, whatever order the files are read in.
6. THE Drift Detector SHALL treat a tag naming `REQ-N` as covering `REQ-N` and every ID that starts with `REQ-N.`, both for pairing and for tracing, so that `REQ-2` covers `REQ-2.1` but `REQ-1` does not cover `REQ-10`.
7. THE Drift Detector SHALL NOT treat a tag naming `REQ-N.M` as covering `REQ-N` when pairing.

### Requirement 6: Detect signature drift

**User Story:** As a developer, I want to know when a function's signature no longer matches design.md, so that the spec and the code agree on how the function is called.

#### Acceptance Criteria

1. WHEN a paired function or method differs from its declaration in name, parameter names, parameter order, parameter kinds (positional-only, keyword-only, `*args`, `**kwargs`), default values, parameter annotations or return annotation, THE Drift Detector SHALL report one HAUNTED finding for it that lists every difference with the spec value and the code value.
2. THE Drift Detector SHALL treat two annotations or defaults as equal when they differ only in formatting, or in these equivalent spellings: `Optional[X]` and `X | None`; `Union[A, B]` and `A | B`; the `typing` aliases `List`, `Dict`, `Set`, `FrozenSet`, `Tuple` and `Type` and their builtin forms; names with and without the `typing.` prefix.
3. THE Drift Detector SHALL ignore function bodies, docstrings, decorators and whether a function is `async`.
4. WHEN a paired function or method matches its declaration, THE Drift Detector SHALL report an ALIVE finding for it.

### Requirement 7: Detect schema drift

**User Story:** As a developer, I want to know when a model's fields no longer match design.md, so that the spec and the code agree on the shape of the data.

#### Acceptance Criteria

1. THE Spec Parser and THE Code Scanner SHALL take a model's fields from the annotated assignments in its own class body, excluding `ClassVar` fields, names that start with `_`, and `model_config`.
2. THE Spec Parser and THE Code Scanner SHALL treat a field as optional when it has a default or a default factory (`= value`, `Field(value)`, `Field(default=...)`, `Field(default_factory=...)`, `field(default=...)` or `field(default_factory=...)`), and as required otherwise, including `Field(...)`.
3. WHEN a paired model differs from its declaration in its set of field names, a field's annotation, a field's required or optional status, or a field's default, THE Drift Detector SHALL report one HAUNTED finding for it that lists every difference with the spec value and the code value.
4. THE Drift Detector SHALL apply the equivalences of Requirement 6 to field annotations and defaults, and SHALL ignore field order and inherited fields.
5. WHEN a paired model matches its declaration, THE Drift Detector SHALL report an ALIVE finding for it.

### Requirement 8: Detect dead interfaces and untraced requirements

**User Story:** As a developer, I want to know when design.md promises code that does not exist, and which requirements nothing traces to, without behavioural requirements being reported as failures.

#### Acceptance Criteria

1. WHEN an interface declaration has no paired code element, THE Drift Detector SHALL report a DEAD finding for it with its `design.md` location.
2. WHEN a declared class is DEAD, THE Drift Detector SHALL NOT report its declared methods separately, so that each cause gives one finding.
3. WHEN a requirement has no interface declarations, for itself or any of its criteria, and no spec tag names it or any of its criteria, THE Drift Detector SHALL count it as UNTRACED and SHALL NOT report a finding for it.
4. WHEN a requirement has no interface declarations and a spec tag names it or one of its criteria, THE Drift Detector SHALL report an ALIVE finding for it.
5. THE Drift Detector SHALL NOT report DEAD findings for requirements or for individual acceptance criteria.

### Requirement 9: Detect ghost code

**User Story:** As a developer, I want to know when code claims to implement a requirement that the spec does not contain, so that stale or mistyped tags do not hide drift.

#### Acceptance Criteria

1. WHEN a spec tag names an ID that no spec defines, or a qualified ID that its named spec does not define, THE Drift Detector SHALL report a GHOST finding for that tag with its code location.
2. WHEN one code element carries several unknown IDs, THE Drift Detector SHALL report one GHOST finding per unknown ID.

### Requirement 10: Describe each finding

**User Story:** As a developer, I want every finding to say what is wrong, how serious it is, and where to look in both the spec and the code, so that I can act on it quickly.

#### Acceptance Criteria

1. THE Drift Detector SHALL give each finding an ID, a status, a severity, its requirement IDs, a spec location (file and line) and a code location (file and line).
2. THE Drift Detector SHALL leave the code location empty for DEAD findings and the spec location empty for GHOST findings.
3. THE Drift Detector SHALL derive each finding ID from what the finding is about (spec, requirement ID and declaration name; or, for a GHOST, source file, element name and tag ID), not from line numbers, so that the ID stays the same across runs and when unrelated lines move.
4. THE Drift Detector SHALL assign severity `high` to DEAD findings and to HAUNTED findings where a name, parameter or field was added, removed, renamed, reordered or changed kind, or a field's required or optional status changed.
5. THE Drift Detector SHALL assign severity `medium` to GHOST findings and to HAUNTED findings where only annotations differ, `low` to HAUNTED findings where only defaults differ, and `none` to ALIVE findings.
6. WHEN a HAUNTED finding has differences of several kinds, THE Drift Detector SHALL give it the highest severity among them.
7. THE Drift Detector SHALL give each DEAD and GHOST finding a one-line plain-text hint with the suggested next step, and no diff.
8. THE Drift Detector SHALL express file paths relative to the project root, with `/` as the separator.

### Requirement 11: Propose fixes in both directions

**User Story:** As a developer, I want two ready-made patches for each HAUNTED finding, one for the spec and one for the code, so that I can choose which side is right.

#### Acceptance Criteria

1. WHEN a scan reports a HAUNTED finding, THE Fix Generator SHALL produce two fix proposals: direction `spec`, a unified diff that changes the declaration in `design.md` to match the code; and direction `code`, a unified diff that changes the source file to match `design.md`.
2. THE Fix Generator SHALL limit `code` proposals to the signature lines of functions and methods and the field lines of models, and SHALL never change a function body.
3. WHEN a `code` proposal renames a function, method, class or parameter, or removes a parameter, THE Fix Generator SHALL add a note that the function body and callers may still use the old name.
4. THE Fix Generator SHALL write each diff with paths relative to the project root and `a/` and `b/` prefixes, so that `git apply` can apply it from the project root.
5. WHEN either proposal for a HAUNTED finding is applied and the project is scanned again, THE Drift Detector SHALL report the declaration as ALIVE, with the same finding ID unless the `spec` proposal renamed the declaration.
6. THE Fix Generator SHALL build proposals deterministically, without an LLM.
7. THE Fix Generator SHALL NOT produce diffs for ALIVE, DEAD or GHOST findings.

### Requirement 12: Apply a fix only on explicit request

**User Story:** As a developer, I want nothing in my files to change unless I name the fix and ask for it, so that Revenant is safe to run anywhere, including CI.

#### Acceptance Criteria

1. THE CLI SHALL NOT modify any file during `revenant scan`, or during `revenant fix` without `--apply`.
2. WHEN `revenant fix <finding-id> --direction spec|code` runs, THE CLI SHALL scan the project again, print that finding's proposal for the given direction, and exit with code 0.
3. WHEN `--apply` is added, THE CLI SHALL write the proposed change to the target file, print the path of the changed file, and exit with code 0.
4. WHEN the CLI applies a proposal, THE CLI SHALL keep the target file's encoding and line endings.
5. IF the finding ID is not in the current scan, or the finding is not HAUNTED, THEN THE CLI SHALL change nothing, explain why on standard error, and exit with code 2.

### Requirement 13: Scan from the command line

**User Story:** As a developer or CI job, I want one command that scans a project and signals drift through its exit code, so that Revenant can run headless.

#### Acceptance Criteria

1. THE CLI SHALL provide `revenant scan [path] --format json|md`, where `path` defaults to the current directory and `--format` defaults to `md`.
2. THE CLI SHALL write the report to standard output and errors to standard error.
3. WHEN a scan completes and no finding has a failing status, THE CLI SHALL exit with code 0.
4. WHEN a scan completes and at least one finding has a failing status, THE CLI SHALL exit with code 1.
5. THE CLI SHALL treat HAUNTED, DEAD and GHOST as failing statuses by default.
6. WHERE `--fail-on` lists one or more of HAUNTED, DEAD and GHOST, THE CLI SHALL treat only the listed statuses as failing.
7. THE CLI SHALL NOT let the UNTRACED count affect the exit code.
8. IF any parse error or other tool error occurs, THEN THE CLI SHALL report every error with its file and line where known, report no findings, and exit with code 2.
9. WHERE `--show-alive` is given, THE CLI SHALL include ALIVE findings in the Markdown report. Without it, the CLI SHALL NOT list ALIVE findings (Requirement 14.6). The flag does not change any exit code.

### Requirement 14: Report in JSON and Markdown

**User Story:** As a developer, I want a machine-readable report for tools and a readable report for people, so that the same scan serves CI and code review.

#### Acceptance Criteria

1. WHEN `--format json` is given, THE Reporter SHALL output a JSON report serialized from the report's Pydantic models.
2. THE Reporter SHALL include in the JSON report a schema version, the number of findings per status, the UNTRACED count with the list of UNTRACED requirement IDs, every finding as described in Requirement 10, both fix proposals for each HAUNTED finding, and any errors.
3. WHEN `--format md` is given, THE Reporter SHALL output a Markdown report that starts with a summary of the ALIVE, HAUNTED, DEAD and GHOST counts and the UNTRACED count with its requirement IDs, then groups findings by spec and by requirement in numeric ID order, then lists GHOST findings in a group of their own.
4. THE Reporter SHALL show, in the Markdown report, one plain-language sentence for each difference of each HAUNTED finding (Requirement 18), both of its fix proposals as `diff` code blocks, and the hint of each DEAD and GHOST finding.
5. THE Reporter SHALL use the status names ALIVE, HAUNTED, DEAD and GHOST, and the summary label UNTRACED, exactly, in both formats.
6. WHEN `--format md` is given without `--show-alive`, THE Reporter SHALL list only the non-ALIVE findings, and WHEN any ALIVE finding is hidden, SHALL end the findings with a line such as `62 ALIVE (hidden; use --show-alive)`.
7. WHEN `--show-alive` is given, THE Reporter SHALL list the ALIVE findings too, in the same order as the other findings, and SHALL NOT print the hidden-count line.
8. THE Reporter SHALL show the summary table with the counts of all four statuses and the UNTRACED count, whether or not ALIVE findings are listed.

### Requirement 15: Deterministic results

**User Story:** As a developer running Revenant in CI, I want identical input to give identical output, so that results can be trusted and compared.

#### Acceptance Criteria

1. WHEN the same project content is scanned twice, THE Reporter SHALL produce byte-identical JSON and Markdown, whether files use LF or CRLF line endings.
2. THE Reporter SHALL exclude timestamps, durations, absolute paths, user names, host names and random values from reports.
3. THE Reporter SHALL order findings by a fixed key (spec name, requirement ID in numeric order, declaration name, file path, line) that does not depend on file system order.
4. THE Reporter SHALL write JSON as UTF-8 with a fixed key order, fixed indentation and `\n` line endings.
5. THE Spec Parser, THE Code Scanner and THE Drift Detector SHALL NOT call an LLM or use the network.

### Requirement 16: Round-trip property of extracted code

**User Story:** As a maintainer, I want property-based tests showing that rendering and extracting code agree, so that the `code` fixes Revenant writes are read back exactly as intended.

#### Acceptance Criteria

1. THE Code Scanner SHALL include a renderer that turns an extracted signature or model back into Python source.
2. FOR ALL signatures and models generated by the Hypothesis strategies, THE Code Scanner SHALL extract from the rendered source a signature or model equal to the original.

### Requirement 17: Example target with seeded drift

**User Story:** As a maintainer and demo presenter, I want a small realistic app with known drift, so that tests and demos show every finding type.

#### Acceptance Criteria

1. THE repository SHALL contain `examples/candy_ledger/`, a FastAPI app for a trick-or-treat candy inventory with 4 to 6 endpoints and 2 Pydantic models, and its own spec in `examples/candy_ledger/.kiro/specs/candy-ledger/` with `requirements.md` and a `design.md` that has an `## Interfaces` section.
2. THE candy_ledger code SHALL use both tag forms, the `@implements` decorator and the `# spec:` comment.
3. WHEN `revenant scan examples/candy_ledger` runs on the main branch, THE CLI SHALL report only ALIVE findings and an UNTRACED count of 0, and exit with code 0.
4. THE repository SHALL have a git branch `haunted` that differs from the main branch only inside `examples/candy_ledger/` and seeds exactly one signature drift, one schema drift, one dead interface and one ghost tag.
5. WHEN `revenant scan examples/candy_ledger` runs on the `haunted` branch, THE CLI SHALL report exactly two HAUNTED findings (one signature, one schema), one DEAD finding and one GHOST finding, an UNTRACED count of 0, and exit with code 1.
6. THE file `examples/candy_ledger/SEEDED_DRIFT.md` SHALL list each seeded drift with the finding it is expected to produce.
7. THE test suite SHALL check the `haunted` branch's expected findings without switching the working tree's branch.

### Requirement 18: Plain-language differences

**User Story:** As a developer reading a report, I want each difference explained in one plain sentence, so that I understand the drift without decoding difference kinds.

#### Acceptance Criteria

1. THE Reporter SHALL describe each Difference in one plain-language sentence, produced by `report/wording.py` from the difference's kind, subject and values, and SHALL cover every difference kind.
2. THE wording SHALL show the names of functions, parameters and fields in backticks, SHALL show values as plain text, SHALL show a missing value as `none`, and SHALL join a declared value and a code value with an arrow, as in `Default changed: `amount` 1 → 5`.
3. THE Markdown report SHALL show these sentences in place of a table of raw difference kinds.
4. THE JSON report SHALL keep each difference's raw kind and SHALL add the sentence as a `message` field placed right after `kind`.
5. THE wording SHALL be a pure function of the difference, so that the same difference always gives the same sentence.

### Requirement 19: Unattached spec comments

**User Story:** As a developer who writes `# spec:` comments, I want a comment that Revenant cannot attach to a definition to be reported, so that a misplaced tag does not fail silently.

#### Acceptance Criteria

1. WHEN a `# spec:` comment names a `REQ-` ID but is not attached to a definition (Requirements 3.6 and 3.7), and Requirement 19.6 does not cover it, THE Code Scanner SHALL report a warning at the comment's line.
2. THE warning SHALL read "Unattached spec comment at <file>:<line>: a blank line or other code separates it from the definition" when a definition follows the comment in the same file, and "Unattached spec comment at <file>:<line>: no definition follows it" when none does.
3. WHEN the definition that follows an unattached comment has the qualified name of a DEAD declaration, THE Drift Detector SHALL add to that finding's hint a sentence that names the comment's file and line, and the hint SHALL remain one line.
4. THE Reporter SHALL list the warnings after the errors in the Markdown report, in a Warnings section, and SHALL list them in the JSON report in a `warnings` list.
5. THE CLI SHALL NOT let a warning change the findings or the exit code, and a scan that has only warnings SHALL report its findings as it would without them.
6. WHEN a `# spec:` comment whose text contains `REQ-` sits at the end of a code line that is not a `def` or `class` line (Requirement 3.14), THE Code Scanner SHALL report a warning at the comment's line. The warning SHALL read "<file>:<line>: Spec comment at the end of a code line is not a tag. Put it on the def/class line or on its own line above the definition." and SHALL name no definition, so that it adds no sentence to a DEAD hint.

### Requirement 20: Finding kind

**User Story:** As a developer and as a reader of the Spec Graveyard, I want each finding to say what kind of element it describes, so that nobody has to guess the kind from a name.

#### Acceptance Criteria

1. THE Drift Detector SHALL give each finding a kind, one of `function`, `method`, `class`, `model` or `requirement`.
2. THE Drift Detector SHALL derive the kind of a finding about a declaration or an element from its shape and qualified name: a function is `function`, or `method` when its qualified name holds a dot; a class with a data model is `model`; any other class is `class`. THE Drift Detector SHALL NOT derive the kind from the letter case of a name.
3. THE Drift Detector SHALL give the ALIVE finding of a traced requirement the kind `requirement`, and SHALL give GHOST findings the kind of the element that carries the tag.
4. THE JSON report SHALL include `kind` in each finding.

### Requirement 21: Requirement titles in the report

**User Story:** As a reader of the Spec Graveyard, I want each requirement's title in the report, so that the graveyard can show it on the sign of its plot.

#### Acceptance Criteria

1. THE Reporter SHALL include a `requirement_titles` object in the report. It has one entry for each requirement that has a title, keyed by the qualified requirement ID (`spec/REQ-N`) and valued by that title from requirements.md.
2. THE `requirement_titles` object SHALL list its keys in sorted order, so that identical input gives identical output (Requirement 15.1).
3. A requirement without a title SHALL NOT appear in the `requirement_titles` object.
4. WHEN a scan reports errors, THE report SHALL have an empty `requirement_titles` object.

### Requirement 22: Contracts in the report

**User Story:** As a reader of the report, I want to see which acceptance criteria are enforced by a runtime contract, so that I know which parts of the spec fail loudly when the code breaks them.

#### Acceptance Criteria

1. WHEN a definition carries `@requires` or `@ensures` from `revenant.runtime`, THE Code Scanner SHALL record each contract's kind and requirement reference on the code element, and SHALL treat the reference as a tag, so that it traces its requirement (Requirement 8) and an unknown ID is a GHOST (Requirement 9).
2. THE Reporter SHALL include an `enforced` list in the report, with one entry for each contract whose reference resolves to a spec: the qualified requirement ID, the contract kind, the subject and the location, ordered by spec, requirement ID in numeric order, subject and line.
3. WHEN a scan reports errors, THE report SHALL have an empty `enforced` list.
4. WHEN at least one criterion is enforced, THE Markdown report SHALL state, after the UNTRACED line, how many criteria are enforced by contracts and which.

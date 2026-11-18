# Design Document: drift-detector-core

## Overview

Revenant reads a project once, builds an in-memory model of its specs and of its tagged Python code, and derives findings from those two models with pure functions. File system access happens only at the edges: `project.py` reads files, and `cli.py` prints output or applies a fix. Everything in between is a deterministic function of file contents, which is what makes byte-identical reports possible (Requirement 15).

```mermaid
flowchart LR
    A[project.py<br/>discover + read files] --> B[spec_parser<br/>requirements.md, design.md]
    A --> C[code_scanner<br/>ast + tokenize]
    B --> D[drift/linking<br/>resolve tags]
    C --> D
    D --> E[drift/pairing]
    E --> F[drift/comparison]
    F --> G[drift/findings<br/>status, severity, IDs, hints, UNTRACED]
    G --> H[fixes<br/>2 proposals per HAUNTED]
    G --> I[report<br/>JSON, Markdown]
    H --> I
    I --> J[cli.py<br/>stdout + exit code]
    H --> K[cli.py fix --apply]
```

The same declaration extractor (`code_scanner/declarations.py`) reads both the Python blocks in `design.md` and the project's source files. Both sides of every comparison are therefore built and normalised by one piece of code, so a difference can only come from the text, never from two parsers disagreeing.

## Architecture

### Module layout

This follows `structure.md`, which lists the three top-level modules this design adds: `models.py`, `project.py` and `engine.py`.

| Module | Responsibility | Requirements |
| --- | --- | --- |
| `runtime.py` | `implements` decorator; standard library only | 3.1 to 3.4 |
| `models.py` | All shared Pydantic models: shapes, spec model, findings, report | 10, 14.2 |
| `project.py` | Find specs and Python files; skip files without `REQ-`; read files and record encoding and line endings | 1.1, 1.6, 4.1, 4.2, 4.7, 15.1 |
| `spec_parser/markdown_lines.py` | Classify Markdown lines as text, fenced code or comment, for both spec parsers | 1.2, 2.1 |
| `spec_parser/requirements_parser.py` | `requirements.md` to `Requirement` models | 1.2 to 1.5 |
| `spec_parser/design_parser.py` | `## Interfaces` blocks to `InterfaceDeclaration` models | 2.1 to 2.8 |
| `spec_parser/spec_loader.py` | Build `Spec` models for every spec in the project | 1.1, 1.6 |
| `code_scanner/annotations.py` | Canonical text for annotations and defaults | 6.2, 7.4 |
| `code_scanner/declarations.py` | `ast` node to `FunctionSignature` or `ClassShape` | 4.4, 4.5, 7.1, 7.2 |
| `code_scanner/tags.py` | Read `@implements` decorators and `# spec:` comments | 3.5 to 3.12 |
| `code_scanner/source_scanner.py` | One source file to `CodeElement` models | 4.3 to 4.6 |
| `code_scanner/rendering.py` | `FunctionSignature` and `ClassShape` back to Python source | 16.1 |
| `drift/linking.py` | Resolve tag references to specs; coverage; tracing; GHOSTs; ambiguity errors | 3.9 to 3.11, 5.6, 5.7, 9 |
| `drift/pairing.py` | Pair declarations with code elements | 5 |
| `drift/comparison.py` | Signature and model differences | 6, 7 |
| `drift/findings.py` | Findings, IDs, severity, hints, UNTRACED | 8, 10 |
| `fixes/source_patching.py` | Replace a signature or field lines in Python text | 11.2 |
| `fixes/proposals.py` | Build and verify both proposals for a HAUNTED finding | 11.1, 11.3, 11.5 |
| `fixes/unified_diff.py` | `difflib` diff with `a/` and `b/` paths | 11.4 |
| `fixes/applying.py` | Write a fix, keeping encoding and line endings | 12.3, 12.4 |
| `report/wording.py` | One plain-language sentence per difference | 18.1, 18.2, 18.5 |
| `report/json_report.py` | JSON rendering, with each difference's `message` | 14.1, 14.2, 15.4, 18.4 |
| `report/markdown_report.py` | Markdown rendering, sentences, ALIVE visibility | 14.3 to 14.8, 18.3 |
| `engine.py` | Orchestrates a scan; public Python entry point | 12.2, 13 |
| `cli.py` | Typer commands `scan` and `fix` | 12, 13 |

`spec_parser` imports `code_scanner.declarations` and `code_scanner.annotations`. No other package imports across the pipeline in the reverse direction.

### Determinism rules

These rules apply in every module and implement Requirement 15:

1. Every collection that reaches a report is a tuple sorted by an explicit key. Sets and dicts are never iterated directly.
2. Requirement IDs sort by their numbers as integers: `REQ-2` < `REQ-2.1` < `REQ-10`.
3. Paths are relative to the project root and use `/`.
4. `project.py` turns CRLF into LF when it reads a file and remembers the original style. Everything downstream sees LF only.
5. Reports contain no time, duration, absolute path, user, host or random value. The tool version is included, so identical input means identical files and the same Revenant version.
6. No module on the detection path imports an LLM client or a network library.

## Components and Interfaces

### Project reading (`project.py`)

- Specs (`discover_specs`): each direct subfolder of `<root>/.kiro/specs/` that contains a `requirements.md` file, as folder names sorted by code point. A missing project folder, a missing `.kiro/specs/` folder, or one with no spec in it is a `discovery` error (1.6).
- Python files: a walk of the root that prunes hidden directories, `__pycache__`, `venv`, `node_modules`, `build`, `dist`, `site-packages`, and any subdirectory containing `.kiro/specs/` (a nested project, such as `examples/candy_ledger/` when Revenant scans itself). Results are sorted by relative path.
- Pre-filter (4.7): a Python file's raw bytes are checked for `b"REQ-"` before anything else. A file without it is skipped: `read_source_file` returns `None`, and the file is never decoded or parsed, so it cannot cause an error. Every tag contains that text, so no tag is lost. Specs are never pre-filtered.
- Reading: bytes are decoded as UTF-8, with a UTF-8 BOM removed and remembered. A file that passes the pre-filter but does not decode becomes a `ScanError` of kind `encoding`, located at the line of the first bad byte. A file that cannot be read at all is a `discovery` error.
- Line endings: `newline` is `"\r\n"` if the file contains CRLF, otherwise `"\r"` if it contains a bare CR, otherwise `"\n"`. The text is normalised to LF, bare CRs included, because Python's parser treats a bare CR as a line break too. Downstream code must split text on `"\n"` only, never with `str.splitlines()`, which also breaks on characters such as form feed and `\u2028` and would shift line numbers away from `ast`'s.
- Error messages name files by their relative path only, so no absolute path reaches a report (15.2).

### Requirements parsing (`spec_parser/requirements_parser.py`)

A line-based state machine. It never guesses: a line that looks like structure but is malformed is a `spec_syntax` error rather than silently ignored, because an ignored heading or criterion would surface later as a misleading GHOST or UNTRACED.

- Skipped regions: fenced code blocks (up to three spaces of indent, three or more backticks or tildes, closed by the same character at least as many times) and HTML comments (`<!--` at the start of a line, up to the line containing `-->`). Nothing inside them counts, so a commented-out requirement is gone. A fence or comment that is never closed is an error.
- `### Requirement N` or `### Requirement N: Title` starts requirement N (`^### Requirement (\d+)(?::[ \t]*(.*?))?[ \t]*$`, ASCII digits only). An empty title is `None`. Two near misses are errors, in any letter case: a level-3 heading whose text starts with the word "requirement" (`### Requirement One`, `### Requirement 1 - Title`, `### Requirement ٣`), and a heading at any level where that word is followed by a number (`## Requirement 1`). `## Requirements` and `## Requirement traceability` are ordinary headings.
- `**User Story:**` (or `**User Story**:`) starts the user story; it continues to the next blank line or heading.
- `#### Acceptance Criteria` starts the criteria list. Inside a requirement, any other heading or label line that reads "acceptance criteria", such as `### Acceptance Criteria` or `**Acceptance Criteria**`, is an error. Each line matching `^(\d+)\.(?:[ \t]+(.*))?$` at column 0 starts criterion M. A following non-blank line continues it if it comes straight after, or if it is indented after a blank line, as in Markdown. A non-indented paragraph after a blank line belongs to no criterion. A column-0 line that looks like another kind of list item (`- x`, `* x`, `1) x`, `1.5 x`) is an error, since only numbered items get IDs.
- Text is stripped line by line and joined with single spaces.
- Headings may be indented by up to three spaces, as in Markdown. A `####` or deeper heading ends the criteria list; a `#`, `##` or `###` heading ends the requirement. Text outside requirements, such as the introduction and glossary, is ignored.
- IDs are `REQ-N` and `REQ-N.M` from the written numbers, so `### Requirement 007` is requirement 7. A repeated number is an error naming both lines; the first occurrence is kept.
- Requirements and criteria are returned in file order. Lines may end in a stray `\r`, which is ignored.

### Markdown line classes (`spec_parser/markdown_lines.py`)

Both spec parsers classify lines with one shared function, so fenced code blocks and HTML comments are recognised identically in `requirements.md` and `design.md`. Each line is text, a fence opening (with the first word of its info string and its indent), code, a fence closing, or part of a comment. An unclosed fence or comment is an error at its opening line, of kind `spec_syntax` or `design_syntax` depending on the file.

### Design parsing (`spec_parser/design_parser.py`)

- The section starts at a text line that is exactly `## Interfaces` and ends at the next level-1 or level-2 heading. Headings inside code blocks or comments do not count, and a `###` heading does not end the section.
- Inside it, a text line starting with `Implements:` at column 0 sets the pending IDs, split on commas, with repeats dropped. Each must match `REQ-\d+(?:\.\d+)*` and be defined by the same spec's `requirements.md`; an `Implements:` line with no IDs is an error. An `Implements:` line outside the section is an error, since it would otherwise be silently ignored.
- The next line that is neither blank nor part of an HTML comment must open a fence whose info string starts with the word `python` (backticks or tildes); anything else is a `design_syntax` error at the `Implements:` line. A `python` fence in the section with no pending IDs is also an error. `python` fences outside the section are ignored, as are non-`python` fences (for example `mermaid`) everywhere.
- The block body is the lines between the fences, with the opening fence's indent removed as in Markdown. It is parsed with `parse_python`. Line `k` of the block is line `fence_line + k` of `design.md`, which maps both syntax errors and declaration locations. `block_first_line` and `block_last_line` are the body's first and last lines in `design.md`.
- Every top-level `def`, `async def` and `class` becomes an `InterfaceDeclaration`, located at its `def` or `class` line. Every method of a declared class also becomes one, with qualified name `Class.method`. Other statements, such as imports, are ignored.
- A qualified name declared twice in one spec's `design.md` is an error naming both lines, even with different IDs: one declaration with `Implements: REQ-1, REQ-2` says the same thing without making pairing ambiguous.

### Spec loading (`spec_parser/spec_loader.py`)

`load_specs` reads each spec from `discover_specs` in order. It parses `requirements.md`, then, if `design.md` exists (`read_optional_spec_file`), parses it against the IDs that `requirement_ids` derives from the requirements. If `requirements.md` cannot be read, `design.md` is not parsed, since every `Implements:` ID would otherwise be reported as undefined. Errors are returned spec by spec, in file order within each spec.

### Declaration extraction (`code_scanner/declarations.py`)

- Functions: parameters come from `ast.arguments` in source order: `posonlyargs`, `args`, `vararg`, `kwonlyargs`, `kwarg`. Positional defaults align with the last parameters of `posonlyargs + args`; keyword-only defaults come from `kw_defaults`, where a missing default is `None`. A bare `*` adds no parameter. Each parameter records its kind, canonical annotation and canonical default. `is_async` is recorded for rendering but never compared (6.3). Decorators, the docstring and the body are not read.
- Methods: every `def` or `async def` directly in the class body, in source order, with `self` or `cls` kept as written. Functions nested in methods or in `if` blocks, and nested classes, are not methods. A name defined twice, as with `@overload` or a property and its setter, appears twice.
- Classes: a class is a Pydantic model if a base is `BaseModel` or ends in `.BaseModel`, and a dataclass if a decorator is `dataclass` or `dataclasses.dataclass`, called or not. The rule reads a class's own bases and decorators only, so a class that inherits from a model defined elsewhere (`class Child(Base)`) is not recognised as a model. Its fields are then not compared, which is a known limit of v1.
- Grammar: `ast` parses with the running Python's grammar, so Revenant must run on a Python at least as new as the syntax of the code it scans. Type parameters (`def f[T]`, Python 3.12) are not part of a signature.
- Fields: each `AnnAssign` with a plain name target, skipping `ClassVar[...]` (with or without `typing.`), names starting with `_`, and `model_config`. The default is read from the value:

| Value | Required | Default | Default factory |
| --- | --- | --- | --- |
| none | yes | | |
| `Field()`, `Field(...)` | yes | | |
| `Field(x)`, `Field(default=x)`, `field(default=x)` | no | `x` | |
| `Field(default_factory=f)`, `field(default_factory=f)` | no | | `f` |
| any other expression `x` | no | `x` | |

### Canonical annotations (`code_scanner/annotations.py`)

`canonical_annotation` copies the node, so the caller's tree is never changed. An `ast.NodeTransformer` then rewrites the copy from the leaves up, and `ast.unparse` prints it, which removes formatting differences such as spacing, quote style and redundant parentheses:

- `Optional[X]` becomes `X | None`.
- `Union[A, B, ...]` becomes `A | B | ...`, keeping member order. `Union[A]` becomes `A`.
- Unions are flattened into one left-to-right chain, so `Union[A, Union[B, C]]`, `A | (B | C)` and `A | B | C` print the same.
- `typing.Name` becomes `Name`.
- `List`, `Dict`, `Set`, `FrozenSet`, `Tuple`, `Type` become `list`, `dict`, `set`, `frozenset`, `tuple`, `type`.

Nothing else is treated as equal. In particular, member order matters (`None | int` is not `int | None`), duplicates are kept, a quoted forward reference (`"Candy"`) is not `Candy`, other `typing` names such as `Sequence` keep their spelling, and only the literal `typing.` prefix is removed (not `t.` after `import typing as t`).

`canonical_default` prints a default with `ast.unparse` only, so `"a"` and `'a'`, or `1_000` and `1000`, are equal. Both functions are idempotent: canonicalising canonical text returns it unchanged.

### Tag reading (`code_scanner/tags.py`)

Decorators (task 1.9). The scanner tracks imports in the file, wherever they appear, including inside functions and `try` blocks:

- `from revenant.runtime import implements [as name]` adds a decorator name. `from revenant.runtime import *` adds `implements`.
- `import revenant.runtime [as name]` and `from revenant import runtime [as name]` add a module alias, so `alias.implements(...)` matches. Without an alias the module is `revenant.runtime`, so `revenant.runtime.implements(...)` matches.

Relative imports, another package's `implements`, a local function of the same name, and `import revenant` followed by `revenant.runtime.implements` are not tags, because the file does not bind the runtime module in those cases.

A decorator is a tag when it is a call to one of those names. Each argument must be a string literal matching the qualified-ID pattern from `tech.md`, the same pattern `implements` checks at run time, so the scanner and the runtime accept the same IDs. Anything else is a `tag` error at the argument's line (3.12). A bare `@implements`, a call with no IDs and a keyword argument are `tag` errors too. Repeated references are dropped, keeping the first occurrence, and the rest keep source order. The module's `ImplementsImports`, `DefinitionTags` and `CommentTag` results are internal to `tags.py`, not shared models.

Comments (task 3.5). `tokenize` yields `COMMENT` tokens. A comment counts only if it matches `^#\s*spec:\s*(.*)$` with `REQ-` in the remainder (3.6), and either stands alone on its line or sits at the end of a `def` or `class` line (3.13, task 3.10). A comment at the end of any other code line is not a tag; it gets the warning of Requirement 19.6. For each `def` or `class`, the scanner walks upward from the line above the `def` or `class` keyword, skipping lines covered by the node's decorators. The first other line must be that comment; a blank line, another comment or code ends the search with no tag (3.7). The comment's items are split on commas and validated like decorator arguments.

### Source scanning (`code_scanner/source_scanner.py`)

Receives only files that passed the `REQ-` pre-filter in `project.py`. Scope: elements come from the module body only. That means top-level functions and classes, and the functions defined directly in a top-level class body (methods). Definitions nested in functions or classes, and definitions inside module-level `if`, `try` or `with` blocks, are not elements. This matches `design_parser`, which also reads only the module body. Their tags are read and have no effect. A comment on or above such a definition still attaches to it, so it gets no warning. This is a documented limit.

Elements: a tagged top-level function or class gets one `CodeElement`, located at its `def` or `class` line. A class element's shape includes all its methods. Every method of a tagged class gets an element named `Class.method`, and so does a tagged method of an untagged class. A method's element carries only its own tags: the class's tags belong to the class element, so a method is never linked to a requirement through its class. Elements appear in source order. Untagged code produces no elements.

Errors: tag errors are reported for every `implements` decorator in the file, including those on definitions outside the scope, so that a malformed tag is never silently ignored. A tagged definition with invalid arguments still yields its element, with the valid references; the engine reports the errors and no findings. A syntax error becomes a `python_syntax` error at the reported line (4.6). Because of the pre-filter, a broken file that contains no tag, such as a template or a Python 2 script, never stops a scan.

Unattached spec comments (task 3.8, Requirement 19). A `# spec:` comment that names a `REQ-` ID, but that no definition attaches to, is a warning, not an error. `unattached_comment_warnings` finds these comments with the same tokenizer and the same attachment rule as tags (3.6 and 3.7). The definition that follows the comment in the same file gives the warning its qualified name. The warning message names the comment's file and line, and says that a blank line or other code separates the comment from the definition. When no definition follows the comment, the message says that no definition follows it instead. A file that is not valid Python gives no warnings, because its syntax error is already reported. Trailing comments (task 3.10, Requirements 3.13, 3.14 and 19.6): a comment at the end of a code line other than a `def` or `class` line, when it names `REQ-`, gets the warning of Requirement 19.6, which names no definition. `attached_comment_line` ignores trailing comments, so a trailing comment on the line above a definition does not attach to it. A comment at the end of a `def` or `class` line is a tag and never a warning.

### Rendering (`code_scanner/rendering.py`)

- A signature renders as `def name(params) -> ret:` on one line, or `async def` when `is_async` is set. Over 88 characters it renders one parameter per line with a trailing comma. The `/` and `*` markers are inserted where the parameter kinds require them.
- A field renders as `name: annotation`, `name: annotation = default`, or `name: annotation = Field(default_factory=f)` for a Pydantic model (`field(default_factory=f)` for a dataclass).
- Requirement 16.2 is the contract: extracting from rendered source gives back an equal shape.

### Linking (`drift/linking.py`)

1. Build an index from each spec name to the set of IDs it defines (`REQ-N` and every `REQ-N.M`).
2. A qualified reference `spec/REQ-x` resolves if that spec defines `REQ-x`; otherwise it is a GHOST.
3. An unqualified reference resolves to the single spec that defines it. If no spec defines it, it is a GHOST. If several do, it is an `ambiguous_reference` error listing them (3.11).
4. Coverage (5.6, 5.7): `covers(reference, target)` is true when `reference == target` or `target.startswith(reference + ".")`. The `.` boundary means `REQ-1` covers `REQ-1.2` but not `REQ-10`, and `REQ-2.1` never covers `REQ-2`. Pairing and tracing both use this one function.
5. Requirement-level tracing: requirement N is traced if any resolved reference covers `REQ-N` or names one of its criteria `REQ-N.M` (8.3, 8.4). A criterion reference traces its requirement for the UNTRACED count, but does not pair with a declaration linked only to `REQ-N` (5.7).

### Pairing (`drift/pairing.py`)

Runs per spec, over declarations and elements sorted by (first requirement ID, qualified name, file, line):

An element is a candidate for a declaration when they are the same kind (function or class) and at least one of the element's references covers at least one of the declaration's requirement IDs (5.1, 5.6). For example, an element tagged `REQ-2` is a candidate for declarations linked to `REQ-2`, `REQ-2.1` or `REQ-2.3`. An element tagged `REQ-2.1` is not a candidate for a declaration linked only to `REQ-2` (5.7).

1. Name pass: each declaration, in sort order, pairs with the first unpaired candidate that has the same name. Other candidates with that name stay unpaired.
2. Rename pass: a remaining declaration pairs with a remaining element when each is the other's only remaining candidate (5.3). This mutual check matters with coverage: an element tagged `REQ-2` that could stand for either of two leftover declarations, `REQ-2.1` and `REQ-2.2`, pairs with neither, and both are reported DEAD rather than guessed.
3. Methods: for each paired class, declared methods pair with code methods of the same name (5.4). A declared method pairs only when the code class has that method. Its element is the first element with the qualified name `Class.method` below the class's line in the same file, so a later class of the same name cannot be mistaken for it.

Unpaired top-level declarations and declared methods missing from their paired class are DEAD. Methods of a DEAD class are not reported (8.2). Unpaired code elements produce no finding; they still count for tracing.

### Comparison (`drift/comparison.py`)

Signatures compare positionally. For each position: a parameter missing on one side, a different name, a different kind, a different annotation, a default present on only one side, or a different default value. The function name and return annotation are compared as well. Models compare fields by name, ignoring order (7.4). Plain classes compare their name only.

Each difference has a kind, which fixes its severity (10.4 to 10.6):

| Difference kind | Severity |
| --- | --- |
| `name` | high |
| `parameter_missing_in_code`, `parameter_extra_in_code`, `parameter_name`, `parameter_kind` | high |
| `parameter_optionality` (default present on one side only) | high |
| `field_missing_in_code`, `field_extra_in_code`, `field_optionality` | high |
| `parameter_annotation`, `return_annotation`, `field_annotation` | medium |
| `parameter_default`, `field_default`, `field_default_factory` | low |

A reordering shows up as `parameter_name` differences at the affected positions, so it is high, as agreed.

### Findings (`drift/findings.py`)

| Finding | Status | Severity | ID format |
| --- | --- | --- | --- |
| Paired declaration, no differences | ALIVE | none | `<spec>/<first-id>/<qualified-name>` |
| Paired declaration with differences | HAUNTED | highest difference | same |
| Unpaired declaration | DEAD | high | same |
| Traced requirement with no declarations | ALIVE | none | `<spec>/REQ-N` |
| Unknown reference | GHOST | medium | `ghost/<file>/<qualified-name>/<reference>` |

Requirements with no declarations and no tags go into `Summary.untraced_requirements` as qualified IDs and produce no finding (8.3). IDs contain no line numbers (10.3). `<first-id>` is the declaration's lowest requirement ID in numeric order.

Hints (10.7), one line each:

- DEAD: ``No code is linked to `add_candy`. Tag its implementation with `@implements("candy-ledger/REQ-2.1")`, or remove the declaration from design.md.``
- GHOST, unknown ID: ``No spec defines `REQ-9`. Correct the tag, or add the requirement to requirements.md.``
- GHOST, unknown spec: ``There is no spec named `candy-legder`. Correct the spec name in the tag.``
- GHOST, qualified ID that a known spec does not define: ``The spec `candy-ledger` does not define `REQ-9`. Correct the tag, or add the requirement to requirements.md.``

Unattached comments in DEAD hints (task 3.8, Requirement 19.3). When the definition that follows an unattached spec comment has the qualified name of a DEAD declaration, the DEAD hint gains one sentence: ``A `# spec:` comment at <file>:<line> is not attached to it: a blank line or other code separates it from the definition.`` The hint stays one line. `mention_unattached_comments` adds the sentence after the DEAD findings exist, so `dead_findings` keeps its signature.

### Fixes (`fixes/`)

`source_patching.py` holds two text operations on Python source, used for both directions:

- Replace signature: the span runs from the `def` keyword of the node to the `:` token that ends the signature, found with `tokenize` at bracket depth 0. That span is replaced with the rendered target signature, keeping the original indentation and the code's `async`. Decorators, docstring and body are outside the span and never change (11.2).
- Replace fields: a changed field's statement lines (`lineno` to `end_lineno`) are replaced with the rendered field. Fields missing on the patched side are inserted after its last field, in the other side's order. Extra fields are deleted.

`proposals.py` builds two `FixPlan`s per HAUNTED finding:

- `code`: patch the source file so the element equals the declaration.
- `spec`: patch the Python text of the declaration's block, then splice the block back into `design.md` between its fences.

Each plan is checked before it is offered. The patched text is re-extracted with `declarations.py` and must compare equal to the target shape. A failed check is an `internal` error (exit 2) rather than a silently wrong patch, which is how 11.5 is guaranteed. A `code` plan that renames a function, method, class or parameter, or removes a parameter, carries the note from 11.3.

`unified_diff.py` calls `difflib.unified_diff` with `fromfile="a/<path>"`, `tofile="b/<path>"`, three lines of context and LF line endings.

`applying.py` checks that the target file's current content still hashes to `FixPlan.base_sha256`. It then restores the original line endings and BOM, writes to a temporary file in the same folder, and swaps it in with `os.replace`. If the hash differs, it writes nothing and reports a tool error.

### Plain-language differences (`report/wording.py`)

`describe_difference` is a pure function of one `Difference` (18.5). Each sentence is a label, a colon and the change. Names of functions, classes, parameters and fields go in backticks. Values are plain text: annotations and defaults as their canonical text, and plain names for parameter kinds (`positional-only`, `positional or keyword`, `keyword-only`, `*args`, `**kwargs`). A missing value is `none`. A declared value and a code value are joined with an arrow (→). A field's status is not shown as two words: the sentence says `Became optional` or `Became required`, according to the code side. A return annotation's difference has the subject `return`, not a name, so its sentence names no function.

| Kind | Sentence (example) |
| --- | --- |
| `name` | Name changed: `add` → `add_candy` |
| `parameter_missing_in_code` | Parameter missing in code: `amount` |
| `parameter_extra_in_code` | Parameter added in code: `amount` |
| `parameter_name` | Parameter renamed: `name` → `candy_name` |
| `parameter_kind` | Parameter kind changed: `amount` keyword-only → positional or keyword |
| `parameter_optionality` | Default changed: `amount` none → 5 |
| `parameter_annotation` | Parameter type changed: `count` int → str |
| `parameter_default` | Default changed: `amount` 1 → 5 |
| `return_annotation` | Return type changed: none → CandyItem |
| `field_missing_in_code` | Field missing in code: `flavor` |
| `field_extra_in_code` | Field added in code: `flavor` |
| `field_optionality` | Became optional: `flavor`, or Became required: `flavor` when the code side is required |
| `field_annotation` | Field type changed: `count` int → str |
| `field_default` | Default changed: `count` 1 → 5 |
| `field_default_factory` | Default factory changed: `tags` list → dict |

Requirement 18.2 gives the default-change sentence as its example. The parameter rename, field type change and missing field sentences are fixed by the examples in the Slice 2 brief, and the other rows follow the same pattern. A test loops over every `DifferenceKind`, so a kind without a sentence fails.

### Reports (`report/`)

- JSON: the model's data (`model_dump(mode="json")`) serialised with `json.dumps(indent=2, ensure_ascii=False)` and followed by `"\n"`. Each difference's `message`, its sentence from `describe_difference`, goes right after its `kind` (18.4). The key order is otherwise the model field order. `schema_version` is `"1"`. The renderer adds `message`, not the model, so `models.py` does not import `report/wording.py`.
- Warnings (Requirement 19.4): the Markdown report shows them in a Warnings section after the Errors section, one bullet each, and the JSON report lists them in a `warnings` list right after `errors`. A warning never changes the findings or the exit code, and a scan with only warnings keeps its findings.
- Markdown: a summary table first (ALIVE, HAUNTED, DEAD, GHOST counts, then UNTRACED with its IDs). Then one `##` section per spec and one `###` section per requirement in numeric order. Each finding shows status, severity, subject, both locations, one plain-language sentence per difference (18.3), both proposals as `diff` blocks with their notes, or its hint. A finding linked to several requirements is listed under its first one. GHOST findings follow in a final `## Ghosts` section.
- ALIVE visibility (14.6 to 14.8): without `show_alive`, ALIVE findings are left out of every section, and a spec or requirement section with no visible finding is left out too. When at least one ALIVE finding is left out, the report ends, after its last section, with the line `N ALIVE (hidden; use --show-alive)`, where N is the number left out. With `show_alive`, ALIVE findings appear in their usual order and no such line is printed. The summary table shows all four status counts and the UNTRACED count either way.

### Engine and CLI (`engine.py`, `cli.py`)

`scan_project(root)` runs the whole pipeline and returns a `ScanResult`. If any `ScanError` exists, the result holds the errors, no findings and no plans (13.8).

`revenant scan [PATH] --format json|md --fail-on HAUNTED,DEAD,GHOST [--show-alive]`

- `--fail-on` takes a comma-separated, case-insensitive list. An unknown status is a usage error.
- `--show-alive` lists the ALIVE findings in the Markdown report (13.9, 14.7). It changes no exit code. The JSON report always holds every finding, so the flag has no effect on it.
- Output goes to standard output as UTF-8 bytes whatever the console code page, so `revenant scan > report.md` writes the same bytes on Windows as on other systems (13.2, 15.4). The sentences contain an arrow (→), which some Windows code pages cannot encode.
- Exit codes: 2 if the result has errors; 1 if any finding's status is in `--fail-on`; otherwise 0. UNTRACED is never consulted (13.7).

`revenant fix FINDING_ID --direction spec|code [--apply] [--path PATH]`

- `--path` (default `.`) names the project. It is an addition to the agreed CLI so that tests and the demo can target `examples/candy_ledger` from the repository root.
- The command runs a fresh scan. It exits 2 if the scan has errors, the ID is unknown, or the finding is not HAUNTED.
- Without `--apply` it prints the diff and its notes, then exits 0. With `--apply` it applies the plan, prints the changed path, then exits 0.

Typer and Click usage errors also exit 2, which matches the tool-error code.

## Interfaces

These blocks follow the format Revenant parses (Requirement 2), so Revenant can check its own code against this document once `revenant scan` runs. Until each piece is implemented and tagged, its declarations are expected to be DEAD.

Status vocabulary and severities.

Implements: REQ-10.1, REQ-14.5

```python
class Status(StrEnum):
    ALIVE = "ALIVE"
    HAUNTED = "HAUNTED"
    DEAD = "DEAD"
    GHOST = "GHOST"


class Severity(StrEnum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    NONE = "none"
```

Difference kinds, which fix severity.

Implements: REQ-10.4, REQ-10.5

```python
class DifferenceKind(StrEnum):
    NAME = "name"
    PARAMETER_MISSING_IN_CODE = "parameter_missing_in_code"
    PARAMETER_EXTRA_IN_CODE = "parameter_extra_in_code"
    PARAMETER_NAME = "parameter_name"
    PARAMETER_KIND = "parameter_kind"
    PARAMETER_OPTIONALITY = "parameter_optionality"
    PARAMETER_ANNOTATION = "parameter_annotation"
    PARAMETER_DEFAULT = "parameter_default"
    RETURN_ANNOTATION = "return_annotation"
    FIELD_MISSING_IN_CODE = "field_missing_in_code"
    FIELD_EXTRA_IN_CODE = "field_extra_in_code"
    FIELD_OPTIONALITY = "field_optionality"
    FIELD_ANNOTATION = "field_annotation"
    FIELD_DEFAULT = "field_default"
    FIELD_DEFAULT_FACTORY = "field_default_factory"
```

Shapes shared by the spec side and the code side. They carry no location, so that round-trip equality (16.2) compares shape only.

Implements: REQ-4.4, REQ-7.1, REQ-7.2

```python
class ParameterKind(StrEnum):
    POSITIONAL_ONLY = "positional_only"
    POSITIONAL_OR_KEYWORD = "positional_or_keyword"
    VAR_POSITIONAL = "var_positional"
    KEYWORD_ONLY = "keyword_only"
    VAR_KEYWORD = "var_keyword"


class Parameter(BaseModel):
    name: str
    kind: ParameterKind
    annotation: str | None = None
    default: str | None = None


class FunctionSignature(BaseModel):
    name: str
    parameters: tuple[Parameter, ...] = ()
    return_annotation: str | None = None
    is_async: bool = False


class ModelKind(StrEnum):
    PYDANTIC = "pydantic"
    DATACLASS = "dataclass"


class ModelField(BaseModel):
    name: str
    annotation: str | None = None
    required: bool = True
    default: str | None = None
    default_factory: str | None = None


class ModelSchema(BaseModel):
    kind: ModelKind
    fields: tuple[ModelField, ...] = ()


class ClassShape(BaseModel):
    name: str
    data_model: ModelSchema | None = None
    methods: tuple[FunctionSignature, ...] = ()
```

Spec model.

Implements: REQ-1.4, REQ-2.4

```python
class Location(BaseModel):
    file: str
    line: int


class Criterion(BaseModel):
    number: int
    text: str
    location: Location


class Requirement(BaseModel):
    number: int
    title: str | None = None
    user_story: str | None = None
    criteria: tuple[Criterion, ...] = ()
    location: Location


class InterfaceDeclaration(BaseModel):
    spec: str
    requirement_ids: tuple[str, ...]
    qualified_name: str
    shape: FunctionSignature | ClassShape
    location: Location
    block_first_line: int
    block_last_line: int


class Spec(BaseModel):
    name: str
    requirements: tuple[Requirement, ...] = ()
    interfaces: tuple[InterfaceDeclaration, ...] = ()
```

Code model.

Contract tags read from `@requires` and `@ensures` (the runtime side is in the `contracts` spec).

Implements: REQ-22.1

```python
class ContractKind(StrEnum):
    REQUIRES = "requires"
    ENSURES = "ensures"


class ContractTag(BaseModel):
    kind: ContractKind
    reference: SpecReference
```

Implements: REQ-3.5, REQ-3.6, REQ-4.4

```python
class SpecReference(BaseModel):
    spec: str | None = None
    requirement_id: str
    location: Location


class CodeElement(BaseModel):
    file: str
    qualified_name: str
    shape: FunctionSignature | ClassShape
    references: tuple[SpecReference, ...] = ()
    location: Location
    contracts: tuple[ContractTag, ...] = ()
```

Finding kinds, which give the shape of a graveyard stone.

Implements: REQ-20.1

```python
class FindingKind(StrEnum):
    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    MODEL = "model"
    REQUIREMENT = "requirement"
```

Kind of a declaration or element, from its shape and name only (`drift/kinds.py`).

Implements: REQ-20.2

```python
def shape_kind(qualified_name: str, shape: FunctionSignature | ClassShape) -> FindingKind: ...
```

Findings and fix proposals.

Implements: REQ-10.1, REQ-10.7, REQ-11.1, REQ-11.3

```python
class Direction(StrEnum):
    SPEC = "spec"
    CODE = "code"


class Difference(BaseModel):
    kind: DifferenceKind
    subject: str
    spec_value: str | None = None
    code_value: str | None = None


class FixProposal(BaseModel):
    finding_id: str
    direction: Direction
    target_file: str
    diff: str
    notes: tuple[str, ...] = ()
```

Finding.

Implements: REQ-10.1, REQ-10.7, REQ-11.1, REQ-11.3, REQ-20.3

```python
class Finding(BaseModel):
    id: str
    status: Status
    severity: Severity
    spec: str | None = None
    requirement_ids: tuple[str, ...] = ()
    subject: str
    kind: FindingKind
    spec_location: Location | None = None
    code_location: Location | None = None
    differences: tuple[Difference, ...] = ()
    hint: str | None = None
    fixes: tuple[FixProposal, ...] = ()
```

Errors and summary.

Implements: REQ-14.2, REQ-13.8

```python
class ErrorKind(StrEnum):
    DISCOVERY = "discovery"
    ENCODING = "encoding"
    SPEC_SYNTAX = "spec_syntax"
    DESIGN_SYNTAX = "design_syntax"
    PYTHON_SYNTAX = "python_syntax"
    TAG = "tag"
    AMBIGUOUS_REFERENCE = "ambiguous_reference"
    INTERNAL = "internal"


class ScanError(BaseModel):
    kind: ErrorKind
    message: str
    location: Location | None = None


class Summary(BaseModel):
    alive: int = 0
    haunted: int = 0
    dead: int = 0
    ghost: int = 0
    untraced: int = 0
    untraced_requirements: tuple[str, ...] = ()
```

Report.

The criteria that a runtime contract enforces, one entry per resolved contract.

Implements: REQ-22.2

```python
class EnforcedCriterion(BaseModel):
    requirement_id: str
    kind: ContractKind
    subject: str
    location: Location
```

Implements: REQ-14.2, REQ-13.8, REQ-21.1, REQ-22.2

```python
class Report(BaseModel):
    schema_version: str = "1"
    tool_version: str
    summary: Summary
    requirement_titles: dict[str, str] = Field(default_factory=dict)
    findings: tuple[Finding, ...] = ()
    errors: tuple[ScanError, ...] = ()
    warnings: tuple[ScanWarning, ...] = ()
    enforced: tuple[EnforcedCriterion, ...] = ()
```

Requirement titles in the report, keyed by `spec/REQ-N`, sorted by key and without untitled requirements (`engine.py`).

The enforced criteria of the report, from the elements' contract tags, in a fixed order (`engine.py`).

Implements: REQ-22.2

```python
def enforced_criteria(elements: list[CodeElement], index: dict[str, frozenset[str]]) -> tuple[EnforcedCriterion, ...]: ...
```

Implements: REQ-21.2, REQ-21.3

```python
def requirement_titles(specs: list[Spec]) -> dict[str, str]: ...
```

Unattached spec comment warnings (task 3.8).

Implements: REQ-19.1, REQ-19.6

```python
class WarningKind(StrEnum):
    UNATTACHED_COMMENT = "unattached_comment"
    TRAILING_COMMENT = "trailing_comment"
```

Implements: REQ-19.1, REQ-19.2

```python
class ScanWarning(BaseModel):
    kind: WarningKind
    message: str
    location: Location
    definition: str | None = None
```

Runtime tag.

Implements: REQ-3.1, REQ-3.2, REQ-3.3

```python
def implements(*requirement_ids: str) -> Callable[[T], T]: ...
```

Project reading.

Implements: REQ-4.1, REQ-4.2, REQ-4.7, REQ-15.1

```python
class SourceFile(BaseModel):
    path: str
    text: str
    newline: str = "\n"
    has_bom: bool = False


def discover_python_files(project_root: Path) -> list[str]: ...


def read_source_file(project_root: Path, relative_path: str) -> SourceFile | ScanError | None: ...


def read_spec_file(project_root: Path, relative_path: str) -> SourceFile | ScanError: ...
```

Spec discovery.

Implements: REQ-1.1, REQ-1.6

```python
def discover_specs(project_root: Path) -> list[str] | ScanError: ...
```

Optional spec files.

Implements: REQ-2.8

```python
def read_optional_spec_file(project_root: Path, relative_path: str) -> SourceFile | ScanError | None: ...
```

Spec loading.

Implements: REQ-1.1, REQ-1.6, REQ-2.8

```python
def load_specs(project_root: Path) -> tuple[list[Spec], list[ScanError]]: ...
```

Requirements parsing.

Implements: REQ-1.2, REQ-1.3, REQ-1.4, REQ-1.5

```python
def parse_requirements(text: str, file: str) -> tuple[list[Requirement], list[ScanError]]: ...


def requirement_ids(requirements: Iterable[Requirement]) -> frozenset[str]: ...
```

Design parsing.

Implements: REQ-2.1, REQ-2.2, REQ-2.3, REQ-2.4, REQ-2.6, REQ-2.7

```python
def parse_design(text: str, file: str, spec_name: str, known_ids: frozenset[str]) -> tuple[list[InterfaceDeclaration], list[ScanError]]: ...
```

Source scanning.

Implements: REQ-4.3, REQ-4.4, REQ-4.6

```python
def scan_source(source: SourceFile) -> tuple[list[CodeElement], list[ScanError]]: ...
```

Unattached spec comment warnings (task 3.8).

Implements: REQ-19.1, REQ-19.2, REQ-19.6

```python
def unattached_comment_warnings(source: SourceFile) -> list[ScanWarning]: ...
```

Decorator tags.

Implements: REQ-3.5

```python
def read_implements_imports(module: ast.Module) -> ImplementsImports: ...
```

Implements: REQ-3.5, REQ-3.12

```python
def read_implements_tags(decorators: list[ast.expr], imports: ImplementsImports, file: str) -> DefinitionTags: ...
```

Comment tags (task 3.5).

Implements: REQ-3.6, REQ-3.12, REQ-3.13, REQ-3.14

```python
def read_comment_tags(text: str, file: str) -> dict[int, CommentTag]: ...
```

Comments attached to a definition (task 3.5).

Implements: REQ-3.6, REQ-3.7

```python
def attached_comment_tag(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, comments: dict[int, CommentTag]) -> CommentTag | None: ...
```

Tags of one definition, from its decorators and its comment (task 3.5).

Implements: REQ-3.8, REQ-3.13

```python
def definition_tags(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef, imports: ImplementsImports, comments: dict[int, CommentTag], file: str) -> DefinitionTags: ...
```

Canonical annotations and defaults.

Implements: REQ-6.2, REQ-7.4

```python
def canonical_annotation(node: ast.expr) -> str: ...


def canonical_default(node: ast.expr) -> str: ...
```

Parsing Python without running it.

Implements: REQ-4.3

```python
def parse_python(source: str) -> ast.Module: ...
```

Declaration extraction.

Implements: REQ-4.4

```python
def extract_signature(node: ast.FunctionDef | ast.AsyncFunctionDef) -> FunctionSignature: ...
```

Implements: REQ-4.4, REQ-4.5, REQ-7.1, REQ-7.2

```python
def extract_class(node: ast.ClassDef) -> ClassShape: ...
```

Rendering.

Implements: REQ-16.1

```python
def render_signature(signature: FunctionSignature, indent: str = "") -> str: ...


def render_class(shape: ClassShape, indent: str = "") -> str: ...
```

Coverage.

Implements: REQ-5.6, REQ-5.7

```python
def covers(reference_id: str, target_id: str) -> bool: ...
```

Pairing model.

Implements: REQ-5.1, REQ-5.6, REQ-6.1, REQ-7.3

```python
class Pairing(BaseModel):
    declaration: InterfaceDeclaration
    element: CodeElement | None = None
```

Pairing.

Implements: REQ-5.1, REQ-5.2, REQ-5.3, REQ-5.4, REQ-5.5

```python
def pair_declarations(spec: Spec, elements: list[CodeElement]) -> list[Pairing]: ...
```

Comparison.

Implements: REQ-6.1, REQ-6.3, REQ-6.4

```python
def compare_signatures(spec_side: FunctionSignature, code_side: FunctionSignature) -> list[Difference]: ...
```

Implements: REQ-6.1, REQ-6.4

```python
def compare_shapes(spec_side: FunctionSignature | ClassShape, code_side: FunctionSignature | ClassShape) -> list[Difference]: ...
```

Model comparison (task 3.2).

Implements: REQ-7.3, REQ-7.4, REQ-7.5

```python
def compare_models(spec_side: ClassShape, code_side: ClassShape) -> list[Difference]: ...
```

Linking.

Implements: REQ-3.9

```python
def spec_index(specs: list[Spec]) -> dict[str, frozenset[str]]: ...
```

Implements: REQ-3.9, REQ-3.10

```python
def candidate_specs(reference: SpecReference, index: dict[str, frozenset[str]]) -> tuple[str, ...]: ...
```

Implements: REQ-3.11

```python
def ambiguous_reference_errors(elements: list[CodeElement], index: dict[str, frozenset[str]]) -> list[ScanError]: ...
```

Implements: REQ-8.3, REQ-8.4

```python
def traced_requirement_numbers(spec_name: str, elements: list[CodeElement], index: dict[str, frozenset[str]]) -> frozenset[int]: ...
```

Implements: REQ-15.3

```python
def requirement_sort_key(requirement_id: str) -> tuple[int, ...]: ...
```

Unknown references (task 3.4).

Implements: REQ-9.1, REQ-9.2, REQ-10.2, REQ-10.7

```python
def ghost_findings(elements: list[CodeElement], index: dict[str, frozenset[str]]) -> list[Finding]: ...
```

Findings.

Implements: REQ-10.4, REQ-10.5

```python
def severity_of(kind: DifferenceKind) -> Severity: ...
```

Implements: REQ-10.6

```python
def highest_severity(differences: list[Difference]) -> Severity: ...
```

Implements: REQ-10.1, REQ-10.3

```python
def finding_id(declaration: InterfaceDeclaration) -> str: ...
```

Implements: REQ-6.1, REQ-6.4, REQ-10.1

```python
def paired_finding(pairing: Pairing) -> Finding: ...
```

Unpaired declarations (task 3.3).

Implements: REQ-8.1, REQ-8.2, REQ-10.2, REQ-10.7

```python
def dead_findings(pairings: list[Pairing]) -> list[Finding]: ...
```

Requirements without declarations (task 3.3).

Implements: REQ-8.3, REQ-8.4, REQ-10.1

```python
def requirement_findings(spec: Spec, elements: list[CodeElement], index: dict[str, frozenset[str]]) -> tuple[list[Finding], list[str]]: ...
```

Unattached comments in DEAD hints (task 3.8).

Implements: REQ-19.3

```python
def mention_unattached_comments(findings: list[Finding], warnings: list[ScanWarning]) -> list[Finding]: ...
```

Fixes.

Implements: REQ-11.1, REQ-11.2, REQ-12.3, REQ-12.4

```python
class FixPlan(BaseModel):
    proposal: FixProposal
    patched_text: str
    base_sha256: str
```

Fix proposals.

Implements: REQ-11.1, REQ-11.2

```python
def propose_fixes(finding: Finding, pairing: Pairing, design_source: SourceFile, code_source: SourceFile) -> tuple[FixPlan, FixPlan]: ...
```

Applying a fix plan.

Implements: REQ-12.3, REQ-12.4

```python
def apply_fix_plan(project_root: Path, plan: FixPlan) -> Path: ...
```

Plain-language differences (task 3.6).

Implements: REQ-18.1, REQ-18.2, REQ-18.5

```python
def describe_difference(difference: Difference) -> str: ...
```

Markdown report.

Implements: REQ-14.3, REQ-14.4, REQ-14.5, REQ-14.6, REQ-14.7, REQ-14.8, REQ-18.3, REQ-19.4

```python
def render_markdown(report: Report, show_alive: bool = False, project_path: str | None = None) -> str: ...
```

JSON report (task 3.9).

Implements: REQ-14.1, REQ-14.2, REQ-18.4

```python
def render_json(report: Report) -> str: ...
```

Engine model.

Implements: REQ-13.1, REQ-12.2

```python
class ScanResult(BaseModel):
    report: Report
    fix_plans: tuple[FixPlan, ...] = ()
```

Scan.

Implements: REQ-13.1, REQ-13.3, REQ-13.4, REQ-13.8, REQ-15.3

```python
def scan_project(project_root: Path) -> ScanResult: ...
```

Fix lookup.

Implements: REQ-12.2, REQ-12.5

```python
def find_fix_plan(result: ScanResult, finding_id: str, direction: Direction) -> FixPlan | None: ...
```

`cli.py` is not declared here: Typer parameters carry `Annotated[...]` metadata that would only add noise. The CLI is covered by tests through `typer.testing.CliRunner`.

## Data Models

All models live in `models.py`, use Pydantic v2 with `model_config = ConfigDict(frozen=True)`, and hold tuples rather than lists, so that values are hashable and immutable. Their declarations are in the Interfaces section above. Example JSON for one HAUNTED finding (diff shortened):

```json
{
  "id": "candy-ledger/REQ-2.1/add_candy",
  "status": "HAUNTED",
  "severity": "low",
  "spec": "candy-ledger",
  "requirement_ids": ["REQ-2.1"],
  "subject": "add_candy",
  "spec_location": {"file": ".kiro/specs/candy-ledger/design.md", "line": 41},
  "code_location": {"file": "candy_ledger/routes.py", "line": 18},
  "differences": [
    {"kind": "parameter_default", "subject": "count", "spec_value": "1", "code_value": "10"}
  ],
  "hint": null,
  "fixes": [
    {"finding_id": "candy-ledger/REQ-2.1/add_candy", "direction": "spec", "target_file": ".kiro/specs/candy-ledger/design.md", "diff": "--- a/...", "notes": []},
    {"finding_id": "candy-ledger/REQ-2.1/add_candy", "direction": "code", "target_file": "candy_ledger/routes.py", "diff": "--- a/...", "notes": []}
  ]
}
```

## Error Handling

- Every parser collects errors instead of stopping at the first one, so a single run reports all problems.
- Any `ScanError` makes the scan return errors only, with no findings or plans, and exit 2 (13.8). Partial findings could be misleading: a spec that fails to parse would turn every tag pointing at it into a GHOST.
- Each error message names the file and line where known and states the expected form, for example: ``design.md:57: `Implements:` must be followed by a ```python block``.
- An `internal` error means a fix failed its own check. It points to a Revenant bug and is reported the same way, never applied.

## Extension Points

Each later spec plugs in without changing the detection path:

- Runtime contracts. `implements` stores the IDs on the object as `__revenant_requirements__` and returns the same object. A later contracts module can read those IDs to find the EARS criteria to enforce at run time. `runtime.py` stays stdlib-only, and any contract machinery lives in its own module.
- Spec Graveyard UI. It reads the JSON report, versioned by `schema_version`. Spec rendering and a committed schema arrive in `drift-detector-hardening`.
- Kiro Crew App heartbeat. It calls `engine.scan_project` repeatedly. Because detection is a pure function of file contents, `project.py` can later cache parsed files by content hash without changing results.
- Kiro Power and CI GitHub Action. Both wrap the CLI, its exit codes and JSON output, or `engine` directly for MCP tools.
- Other languages. `design_parser` dispatches on the fence language, which is only `python` today. `source_scanner` sits behind a small protocol (`scan_source(source) -> elements, errors`) keyed by file extension. Shapes store annotations and defaults as text, so they are not tied to Python's `ast`.
- LLM-drafted suggestions, allowed by `tech.md`. They would be a third, separately labelled proposal kind in `fixes/`, outside the detection path.

## Testing Strategy

Tests mirror `src/revenant/` with one file per module, as `structure.md` requires. End-to-end tests of the example live in `tests/examples/test_candy_ledger.py`.

Property-based tests (Hypothesis):

| Property | Requirements |
| --- | --- |
| Round trip: for generated signatures and class shapes, `extract(render(shape)) == shape` | 16.2 |
| Canonical annotations are idempotent, and each listed equivalent spelling canonicalises to the same text | 6.2 |
| Fix convergence: for generated spec and code shapes that differ, applying the `code` plan makes the code equal the spec, and applying the `spec` plan makes the spec equal the code | 11.5 |
| Bodies untouched: lines outside the signature or field spans are identical before and after a `code` plan | 11.2 |
| Order independence: shuffling file discovery order gives byte-identical JSON | 5.5, 15.1, 15.3 |
| ID stability: inserting blank lines or unrelated functions keeps every finding ID | 10.3 |

Example-based tests cover each acceptance criterion in its module's test file. The CLI is tested through `CliRunner` for exit codes 0, 1 and 2, `--fail-on`, and that `fix` without `--apply` changes no file.

Two rules get dedicated tests because they are easy to get subtly wrong:

- `REQ-` pre-filter (4.6, 4.7): a file with a syntax error and no `REQ-` is skipped with no error; the same file with `REQ-` in a comment gives a `python_syntax` error; a file that is not valid UTF-8 is skipped without `REQ-` and gives an `encoding` error with it.
- Coverage (5.6, 5.7): `REQ-2` covers `REQ-2` and `REQ-2.1`; `REQ-1` does not cover `REQ-10` or `REQ-10.1`; `REQ-2.1` does not cover `REQ-2`. An element tagged `REQ-2` pairs with a lone declaration linked to `REQ-2.1`. An element tagged `REQ-2.1` does not pair with a declaration linked only to `REQ-2`, but still traces requirement 2.

Determinism: a test scans the same fixture twice and also scans a CRLF copy of it, and requires byte-identical JSON and Markdown.

The example target (Requirement 17):

- On the main branch, a scan of `examples/candy_ledger` must give only ALIVE findings, UNTRACED 0 and exit 0.
- For the `haunted` branch, the test runs `git archive --format=tar haunted examples/candy_ledger` and extracts it with `tarfile` into a temporary folder, so the working tree never switches branch. It then requires exactly the four seeded findings and exit 1. If the `haunted` ref is missing, the test fails with a message saying how to fetch it.
- A FastAPI check imports the example app and calls `app.openapi()`. This proves `@implements` leaves the endpoints intact (3.2) without needing an HTTP client. It is why `tech.md` lists `fastapi` as a dev dependency as well as a demo one.

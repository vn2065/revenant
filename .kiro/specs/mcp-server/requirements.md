# Requirements Document

## Introduction

`revenant mcp` runs Revenant as a Model Context Protocol (MCP) server over standard input and output. Kiro's agent can then call two tools inside the chat: `revenant_scan` returns the drift report of a project, and `revenant_fix` returns the fix for one HAUNTED finding and writes it only when asked. Both tools call the same engine and fix code that the `revenant scan` and `revenant fix` commands use, so the server and the command line cannot disagree. The MCP library is an optional extra, `revenant[mcp]`, so installing Revenant without it adds no dependency.

Out of scope: HTTP and SSE transports, MCP resources and prompts, LLM-drafted fixes (a fix stays deterministic), fixing on save, and authentication (the server runs as the local user over stdio).

## Glossary

- **MCP Server**: the process started by `revenant mcp`. It answers Model Context Protocol requests on standard input and output.
- **Scan Tool**: the tool `revenant_scan`.
- **Fix Tool**: the tool `revenant_fix`.
- **Finding ID**: the ID that a report gives a finding, for example `candy-ledger/REQ-2.1/add_candy`.
- **Direction**: `code` or `spec`, the side of a HAUNTED finding that a fix changes.
- **Project Folder**: the folder that holds `.kiro/specs`, given to a tool as `path`.

## Requirements

### Requirement 1: Serving over stdio

**User Story:** As a Kiro user, I want to start Revenant as an MCP server with one command, so that Kiro can launch it and talk to it.

#### Acceptance Criteria

1. WHEN `revenant mcp` runs, THE MCP Server SHALL serve the Model Context Protocol over standard input and standard output until the client closes the connection.
2. THE MCP Server SHALL write only protocol messages to standard output, and SHALL write any log or error text to standard error.
3. IF the `mcp` package is not installed, THEN `revenant mcp` SHALL write a message to standard error that names the `revenant[mcp]` extra, and SHALL exit with code 2.
4. THE MCP Server SHALL offer exactly two tools: `revenant_scan` and `revenant_fix`.

### Requirement 2: An optional extra

**User Story:** As a maintainer, I want the MCP library to be an optional extra, so that the core package keeps its two dependencies.

#### Acceptance Criteria

1. THE package SHALL declare the MCP library in an optional extra named `mcp`, and SHALL NOT list it among its required dependencies.
2. THE `dev` extra SHALL include the MCP library, so that the test suite can run the server.

### Requirement 3: The scan tool

**User Story:** As a Kiro user, I want the agent to scan a project and read the report, so that it knows what has drifted before it changes anything.

#### Acceptance Criteria

1. WHEN the Scan Tool is called with `path`, THE Scan Tool SHALL return the JSON report of that project folder, the same text that `revenant scan --format json` writes for it.
2. THE Scan Tool SHALL take one required argument, `path`, and SHALL NOT write any file.
3. IF `path` is not an existing folder, THEN THE Scan Tool SHALL fail the call with a message that names `path` as the caller gave it.
4. WHEN a scan finds errors, THE Scan Tool SHALL return the report with its `errors` list, and SHALL NOT fail the call.

### Requirement 4: The fix tool

**User Story:** As a Kiro user, I want the agent to show the fix for a HAUNTED finding and to apply it when I say so, so that drift is closed in the same conversation.

#### Acceptance Criteria

1. WHEN the Fix Tool is called with a finding ID and a direction, THE Fix Tool SHALL return a JSON object with the finding ID, the direction, the target file, the notes and the unified diff, and SHALL write nothing unless `apply` is true.
2. WHEN `apply` is true, THE Fix Tool SHALL write the fix, and SHALL return the same JSON object with `applied` set to true.
3. THE Fix Tool SHALL accept `code` and `spec` as the direction, and SHALL fail the call with a message for any other value.
4. IF the finding ID is unknown, names a finding that is not HAUNTED, has no fix in the chosen direction, or comes from a scan that has errors, THEN THE Fix Tool SHALL fail the call with the reason, and SHALL write nothing.
5. IF the target file changed after the scan, or cannot be written, THEN THE Fix Tool SHALL fail the call and SHALL leave the file as it was.
6. THE Fix Tool SHALL take `path` to select the project it scans and fixes, and SHALL use the current folder when `path` is omitted.

### Requirement 5: One engine for the command line and the server

**User Story:** As a maintainer, I want the server and the command line to share one scan and one fix path, so that a fix behaves the same in both places.

#### Acceptance Criteria

1. THE MCP Server SHALL run every scan through `engine.scan_project`, and every fix through `engine.fix_finding`.
2. THE `revenant fix` command SHALL get its fix from `engine.fix_finding`, and SHALL print the same text and exit with the same codes as it did before that function existed.

### Requirement 6: Kiro configuration

**User Story:** As a Kiro user, I want the repository to configure the server for me, so that the agent can use Revenant here without setup in the chat.

#### Acceptance Criteria

1. THE repository SHALL contain `.kiro/settings/mcp.json`, which defines a server named `revenant` that runs `revenant mcp`.
2. THE configuration SHALL auto-approve the Scan Tool, which only reads, and SHALL NOT auto-approve the Fix Tool, which can write.

### Requirement 7: Revenant's own scan

**User Story:** As a maintainer, I want Revenant's own specs to stay in sync with its code, so that this feature is checked by the tool it adds to.

#### Acceptance Criteria

1. WHEN the repository is scanned, THE Drift Detector SHALL report no HAUNTED, DEAD or GHOST finding once this spec is implemented.
2. THE repository scan SHALL NOT list any requirement of this spec as UNTRACED, because each one has an interface declaration or a spec tag.

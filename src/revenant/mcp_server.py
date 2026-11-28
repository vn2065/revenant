"""The MCP server for Revenant: two tools over stdio (mcp-server spec).

The tools are plain functions that call the engine and the fix path the CLI uses, so the server
and `revenant scan` or `revenant fix` cannot disagree. This module imports the `mcp` library, so
only the optional `revenant[mcp]` extra can load it. The CLI imports it only when `revenant mcp` runs.
"""

from pathlib import Path

from revenant.engine import scan_project
from revenant.report.json_report import render_json
from revenant.runtime import implements


@implements("mcp-server/REQ-3.1", "mcp-server/REQ-3.2", "mcp-server/REQ-3.3", "mcp-server/REQ-3.4", "mcp-server/REQ-5.1")
def revenant_scan(path: str) -> str:
    """Scan a Kiro project and return its drift report as JSON.

    `path` is the project folder, the one that holds `.kiro/specs`. Pass an absolute path.
    The scan reads the project and writes nothing. Each finding has a status and an ID. Problems
    that stop the scan are listed under `errors`, and the call still succeeds.
    """
    return render_json(scan_project(_folder(path)).report)


def _folder(path: str) -> Path:
    """Return `path` as a folder, or raise ValueError with the path as the caller gave it."""
    folder = Path(path)
    if not folder.is_dir():
        raise ValueError(f"`{path}` is not a folder.")
    return folder

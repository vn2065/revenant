"""The MCP server for Revenant: two tools over stdio (mcp-server spec).

The tools are plain functions that call the engine and the fix path the CLI uses, so the server
and `revenant scan` or `revenant fix` cannot disagree. This module imports the `mcp` library, so
only the optional `revenant[mcp]` extra can load it. The CLI imports it only when `revenant mcp` runs.
"""

import json
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from revenant.engine import fix_finding, scan_project
from revenant.models import Direction, FixPlan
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


@implements("mcp-server/REQ-4.1", "mcp-server/REQ-4.3", "mcp-server/REQ-4.6", "mcp-server/REQ-5.1")
def revenant_fix(finding_id: str, direction: str, apply: bool = False, path: str = ".") -> str:
    """Return the fix for one HAUNTED finding as JSON, with its diff. Write it to the project only when `apply` is true.

    `direction` is `code` (change the code to match the spec) or `spec` (change the spec to match the code).
    `path` is the project folder, and it defaults to the server's working directory. Pass an absolute path.
    `applied` is true only when the file was written. A fix that is refused fails the call with the reason,
    and nothing is written.
    """
    chosen = _direction(direction)
    project = _folder(path)
    plan = fix_finding(project, finding_id, chosen, apply)
    return _fix_json(plan, applied=apply)


@implements("mcp-server/REQ-1.4")
def build_server() -> FastMCP:
    """Return a server that offers exactly the two Revenant tools, `revenant_scan` and `revenant_fix`."""
    server = FastMCP(
        "revenant",
        instructions="Revenant checks Kiro specs against Python code. revenant_scan returns the drift report. revenant_fix returns the fix for one HAUNTED finding and writes it only when apply is true.",
    )
    server.add_tool(revenant_scan, name="revenant_scan")
    server.add_tool(revenant_fix, name="revenant_fix")
    return server


@implements("mcp-server/REQ-1.1", "mcp-server/REQ-1.2")
def run_stdio() -> None:
    """Serve the tools over standard input and output until the client closes the connection.

    Standard output carries only protocol messages. The server's logs go to standard error.
    """
    build_server().run(transport="stdio")


def _folder(path: str) -> Path:
    """Return `path` as a folder, or raise ValueError with the path as the caller gave it."""
    folder = Path(path)
    if not folder.is_dir():
        raise ValueError(f"`{path}` is not a folder.")
    return folder


def _direction(text: str) -> Direction:
    """Return the direction named by `text`, or raise ValueError. Only `code` and `spec` are accepted."""
    if text not in (Direction.CODE.value, Direction.SPEC.value):
        raise ValueError(f"direction must be `code` or `spec`, not `{text}`.")
    return Direction(text)


def _fix_json(plan: FixPlan, applied: bool) -> str:
    payload = {
        "finding_id": plan.proposal.finding_id,
        "direction": plan.proposal.direction.value,
        "applied": applied,
        "target_file": plan.proposal.target_file,
        "notes": list(plan.proposal.notes),
        "diff": plan.proposal.diff,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

"""The live server: routes, checks, the fix endpoint and `serve` (spec-graveyard Requirements 9, 10 and 11.3 to 11.4).

`create_app` builds one FastAPI application for one project. Every route refuses a Host header
that is not the server's own `127.0.0.1:<port>` or `localhost:<port>`. The fix route also refuses
an Origin header that is not the server's own origin, and a missing or wrong token. The token is
compared in constant time. `live_fix` applies a fix exactly as `revenant fix --apply` does and
returns the rescanned report. `serve` checks the port, then runs uvicorn on 127.0.0.1 only.
"""

import secrets
import socket
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel

from revenant.engine import find_fix_plan, scan_project
from revenant.fixes.applying import ApplyError, apply_fix_plan
from revenant.graveyard.page import render_live_page, report_messages
from revenant.graveyard.versions import content_version, layout_stamp
from revenant.models import Direction, Report, Status
from revenant.runtime import implements

TOKEN_HEADER = "x-revenant-token"
STALE_MESSAGE = "The files changed since this page last scanned."


class PortInUseError(Exception):
    """The chosen port is taken. The CLI reports it and exits 2 (Requirement 9.3)."""


@implements("spec-graveyard/REQ-10.6")
class LiveFixResult(BaseModel):
    status: int
    message: str
    version: str
    report: Report | None = None
    messages: dict[str, list[str]] = {}


@implements("spec-graveyard/REQ-10.1", "spec-graveyard/REQ-10.4", "spec-graveyard/REQ-10.5", "spec-graveyard/REQ-10.6", "spec-graveyard/REQ-10.7")
def live_fix(project_root: Path, finding_id: str, direction: Direction, seen_version: str) -> LiveFixResult:
    """Apply the fix for one HAUNTED finding of a fresh scan, then rescan.

    The checks run in order, and the first failure changes nothing: the content version must be the one
    the page saw (409), the scan must have no errors (400), the finding must be in the scan (400) and
    HAUNTED (400), and its fix must exist (400). The file is written by `apply_fix_plan`, the function
    `revenant fix --apply` uses, so a file that changed under the scan is refused (409).
    """
    version = content_version(project_root)
    if version != seen_version:
        return LiveFixResult(status=409, message=f"{STALE_MESSAGE} The graveyard now shows them as they are.", version=version)
    result = scan_project(project_root)
    if result.report.errors:
        return LiveFixResult(status=400, message="The scan has errors, so no fix is offered. Fix the errors first.", version=version)
    finding = next((item for item in result.report.findings if item.id == finding_id), None)
    if finding is None:
        return LiveFixResult(status=400, message=f"No finding has the ID {finding_id} in the current scan.", version=version)
    if finding.status is not Status.HAUNTED:
        return LiveFixResult(status=400, message=f"{finding.subject} is {finding.status.value}, and only HAUNTED findings have a fix.", version=version)
    plan = find_fix_plan(result, finding_id, direction)
    if plan is None:
        return LiveFixResult(status=400, message=f"No {direction.value} fix is available for {finding.subject}.", version=version)
    try:
        apply_fix_plan(project_root, plan)
    except ApplyError as error:
        return LiveFixResult(status=409, message=str(error), version=content_version(project_root))
    report = scan_project(project_root).report
    return LiveFixResult(
        status=200,
        message=f"Updated {plan.proposal.target_file}.",
        version=content_version(project_root),
        report=report,
        messages=report_messages(report),
    )


@implements("spec-graveyard/REQ-9.6", "spec-graveyard/REQ-10.2", "spec-graveyard/REQ-10.3")
def create_app(project_root: Path, port: int, token: str) -> FastAPI:
    """Return the application that serves the live page of `project_root` on `port`, with `token` as its fix token."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{host}" for host in hosts}
    lock = threading.Lock()
    cache: dict[str, object] = {}

    @app.middleware("http")
    async def refuse_foreign_hosts(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.headers.get("host") not in hosts:
            return PlainTextResponse("This server answers only to its own address.", status_code=403)
        return await call_next(request)

    def current() -> dict[str, object]:
        """Return the report payload, scanning again only when the layout stamp changed (Requirements 11.3 and 11.4)."""
        stamp = layout_stamp(project_root)
        with lock:
            if cache.get("stamp") != stamp:
                report = scan_project(project_root).report
                cache["stamp"] = stamp
                cache["payload"] = {
                    "version": content_version(project_root),
                    "report": report.model_dump(mode="json"),
                    "messages": report_messages(report),
                }
                cache["report"] = report
            return dict(cache)

    @app.get("/")
    def page() -> HTMLResponse:
        state = current()
        payload = state["payload"]
        return HTMLResponse(render_live_page(state["report"], token, payload["version"]))  # type: ignore[arg-type,index]

    @app.get("/api/layout")
    def layout() -> dict[str, str]:
        return {"stamp": layout_stamp(project_root)}

    @app.get("/api/report")
    def current_report() -> object:
        return current()["payload"]

    @app.post("/api/fix")
    async def fix(request: Request) -> Response:
        refusal = _refusal(request, origins, token)
        if refusal is not None:
            return refusal
        try:
            body = await request.json()
        except ValueError:
            body = None
        parsed = _parse_fix_request(body)
        if isinstance(parsed, str):
            return JSONResponse({"status": 400, "message": parsed}, status_code=400)
        finding_id, direction, seen_version = parsed
        with lock:
            result = live_fix(project_root, finding_id, direction, seen_version)
            cache.clear()
        return JSONResponse(result.model_dump(mode="json"), status_code=result.status)

    return app


@implements("spec-graveyard/REQ-9.1", "spec-graveyard/REQ-9.2", "spec-graveyard/REQ-9.3", "spec-graveyard/REQ-9.5")
def serve(project_root: Path, port: int) -> None:
    """Check that `port` is free on 127.0.0.1, print the page address on standard error, and run the server there.

    A busy port raises PortInUseError; no other port is tried. The server never listens on another address.
    """
    import uvicorn

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        try:
            probe.bind(("127.0.0.1", port))
        except OSError as error:
            raise PortInUseError(f"port {port} on 127.0.0.1 is already in use. Stop what uses it, or choose another with --port.") from error
    token = secrets.token_urlsafe(32)
    print(f"Revenant graveyard: http://127.0.0.1:{port}/  (Ctrl+C to stop)", file=sys.stderr, flush=True)
    uvicorn.run(create_app(project_root, port, token), host="127.0.0.1", port=port, log_level="warning")


def _parse_fix_request(body: object) -> tuple[str, Direction, str] | str:
    """Return the finding ID, direction and seen version, or the reason the body is refused. Any other field, such as a path, is ignored."""
    if not isinstance(body, dict):
        return "The request must be a JSON object with finding_id, direction and version."
    finding_id, direction, version = body.get("finding_id"), body.get("direction"), body.get("version")
    if not isinstance(finding_id, str) or not isinstance(version, str):
        return "The request must name finding_id and version as text."
    if direction not in (Direction.CODE.value, Direction.SPEC.value):
        return "direction must be code or spec."
    return finding_id, Direction(direction), version


def _refusal(request: Request, origins: set[str], token: str) -> Response | None:
    """Return the refusal for a fix request that fails the Origin or token check, or None if it may proceed."""
    origin = request.headers.get("origin")
    if origin is not None and origin not in origins:
        return PlainTextResponse("This origin may not change files.", status_code=403)
    presented = request.headers.get(TOKEN_HEADER, "")
    if not secrets.compare_digest(presented.encode("utf-8"), token.encode("utf-8")):
        return PlainTextResponse("The token is missing or wrong.", status_code=403)
    return None

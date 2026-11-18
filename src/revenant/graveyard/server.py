"""The live server's routes and its checks (spec-graveyard Requirements 9.1, 9.6, 10.2 and 10.3).

`create_app` builds one FastAPI application for one project. Every route refuses a Host header
that is not the server's own `127.0.0.1:<port>` or `localhost:<port>`. The fix route also refuses
an Origin header that is not the server's own origin, and a missing or wrong token. The token is
compared in constant time.
"""

import secrets
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, Response

from revenant.engine import scan_project
from revenant.graveyard.page import render_live_page
from revenant.graveyard.versions import content_version, layout_stamp
from revenant.runtime import implements

TOKEN_HEADER = "x-revenant-token"


@implements("spec-graveyard/REQ-9.6", "spec-graveyard/REQ-10.2", "spec-graveyard/REQ-10.3")
def create_app(project_root: Path, port: int, token: str) -> FastAPI:
    """Return the application that serves the live page of `project_root` on `port`, with `token` as its fix token."""
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
    origins = {f"http://{host}" for host in hosts}

    @app.middleware("http")
    async def refuse_foreign_hosts(request: Request, call_next):  # type: ignore[no-untyped-def]
        if request.headers.get("host") not in hosts:
            return PlainTextResponse("This server answers only to its own address.", status_code=403)
        return await call_next(request)

    @app.get("/")
    def page() -> HTMLResponse:
        report = scan_project(project_root).report
        return HTMLResponse(render_live_page(report, token, content_version(project_root)))

    @app.get("/api/layout")
    def layout() -> dict[str, str]:
        return {"stamp": layout_stamp(project_root)}

    @app.get("/api/report")
    def current_report() -> dict[str, object]:
        report = scan_project(project_root).report
        return {"version": content_version(project_root), "report": report.model_dump(mode="json")}

    @app.post("/api/fix")
    async def fix(request: Request) -> Response:
        refusal = _refusal(request, origins, token)
        if refusal is not None:
            return refusal
        # The fix itself arrives in task 3.3. Until then a request that passes the checks is told so.
        return PlainTextResponse("The fix endpoint is not built yet (spec-graveyard task 3.3).", status_code=501)

    return app


def _refusal(request: Request, origins: set[str], token: str) -> Response | None:
    """Return the refusal for a fix request that fails the Origin or token check, or None if it may proceed."""
    origin = request.headers.get("origin")
    if origin is not None and origin not in origins:
        return PlainTextResponse("This origin may not change files.", status_code=403)
    presented = request.headers.get(TOKEN_HEADER, "")
    if not secrets.compare_digest(presented.encode("utf-8"), token.encode("utf-8")):
        return PlainTextResponse("The token is missing or wrong.", status_code=403)
    return None

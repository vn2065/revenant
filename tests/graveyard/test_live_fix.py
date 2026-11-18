"""The fix endpoint on a copy of the haunted example (spec-graveyard Requirements 10.1 and 10.4 to 10.7, task 3.3)."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from revenant.engine import scan_project
from revenant.graveyard.server import create_app, live_fix
from revenant.graveyard.versions import content_version
from revenant.models import Direction

PORT = 8666
TOKEN = "token-for-the-tests"
OWN_HOST = f"127.0.0.1:{PORT}"
EAT_CANDY = "candy-ledger/REQ-3.1/eat_candy"
STOCK_SUMMARY = "candy-ledger/REQ-4.1/stock_summary"


def client_for(project: Path) -> TestClient:
    return TestClient(create_app(project, PORT, TOKEN), base_url=f"http://{OWN_HOST}")


def post_fix(client: TestClient, body: object):  # type: ignore[no-untyped-def]
    headers = {"host": OWN_HOST, "origin": f"http://{OWN_HOST}", "x-revenant-token": TOKEN}
    return client.post("/api/fix", json=body, headers=headers)


def snapshot(project: Path) -> dict[str, bytes]:
    return {str(path.relative_to(project)): path.read_bytes() for path in sorted(project.rglob("*")) if path.is_file()}


def test_a_haunted_fix_changes_the_file_and_returns_alive_in_the_same_response(haunted_project: Path) -> None:
    routes = haunted_project / "candy_ledger" / "routes.py"
    before = routes.read_text(encoding="utf-8")

    response = post_fix(client_for(haunted_project), {"finding_id": EAT_CANDY, "direction": "code", "version": content_version(haunted_project)})

    assert response.status_code == 200
    body = response.json()
    statuses = {finding["id"]: finding["status"] for finding in body["report"]["findings"]}
    assert statuses[EAT_CANDY] == "ALIVE"
    assert body["version"] == content_version(haunted_project)
    assert routes.read_text(encoding="utf-8") != before
    assert "amount: int = 1" in routes.read_text(encoding="utf-8")
    assert body["messages"][EAT_CANDY] == []


def test_the_spec_direction_changes_design_md_and_not_the_code(haunted_project: Path) -> None:
    routes = haunted_project / "candy_ledger" / "routes.py"
    code_before = routes.read_bytes()

    response = post_fix(client_for(haunted_project), {"finding_id": EAT_CANDY, "direction": "spec", "version": content_version(haunted_project)})

    assert response.status_code == 200
    assert routes.read_bytes() == code_before
    design = (haunted_project / ".kiro" / "specs" / "candy-ledger" / "design.md").read_text(encoding="utf-8")
    assert "amount: int = 2" in design


def test_a_stale_version_gives_409_and_changes_nothing(haunted_project: Path) -> None:
    before = snapshot(haunted_project)

    response = post_fix(client_for(haunted_project), {"finding_id": EAT_CANDY, "direction": "code", "version": "an-old-version"})

    assert response.status_code == 409
    assert "changed since this page last scanned" in response.json()["message"]
    assert snapshot(haunted_project) == before


def test_a_finding_that_is_not_haunted_gives_400(haunted_project: Path) -> None:
    before = snapshot(haunted_project)

    response = post_fix(client_for(haunted_project), {"finding_id": STOCK_SUMMARY, "direction": "code", "version": content_version(haunted_project)})

    assert response.status_code == 400
    assert "only HAUNTED findings have a fix" in response.json()["message"]
    assert snapshot(haunted_project) == before


def test_an_unknown_finding_gives_400(haunted_project: Path) -> None:
    response = post_fix(client_for(haunted_project), {"finding_id": "candy-ledger/REQ-99/nothing", "direction": "code", "version": content_version(haunted_project)})

    assert response.status_code == 400


@pytest.mark.parametrize("body", [None, [], {"finding_id": EAT_CANDY}, {"finding_id": EAT_CANDY, "direction": "sideways", "version": "v"}])
def test_a_malformed_body_gives_400(haunted_project: Path, body: object) -> None:
    assert post_fix(client_for(haunted_project), body).status_code == 400


def test_a_path_in_the_body_is_ignored(haunted_project: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside.py"
    outside.write_text("def eat_candy(name: str, amount: int = 2) -> None: ...\n", encoding="utf-8")
    body = {"finding_id": EAT_CANDY, "direction": "code", "version": content_version(haunted_project), "path": str(outside)}

    response = post_fix(client_for(haunted_project), body)

    assert response.status_code == 200
    assert outside.read_text(encoding="utf-8").startswith("def eat_candy(name: str, amount: int = 2)")


def test_the_report_route_carries_the_messages_and_rescans_only_after_a_change(haunted_project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = client_for(haunted_project)
    scans: list[Path] = []
    import revenant.graveyard.server as server

    original = server.scan_project
    monkeypatch.setattr(server, "scan_project", lambda root: scans.append(root) or original(root))
    headers = {"host": OWN_HOST}

    first = client.get("/api/report", headers=headers).json()
    client.get("/api/report", headers=headers)
    assert len(scans) == 1  # no file changed, so no second scan (Requirement 11.4)
    assert first["messages"][EAT_CANDY] == ["Default changed: `amount` 1 → 2"]

    routes = haunted_project / "candy_ledger" / "routes.py"
    routes.write_text(routes.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    client.get("/api/report", headers=headers)
    assert len(scans) == 2


def test_live_fix_matches_the_cli_result(haunted_project: Path) -> None:
    result = live_fix(haunted_project, EAT_CANDY, Direction.CODE, content_version(haunted_project))

    assert result.status == 200
    assert result.report == scan_project(haunted_project).report

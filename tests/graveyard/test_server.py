"""The live server's routes and checks, in-process with FastAPI's TestClient (spec-graveyard Requirements 9.4, 9.6, 10.2 and 10.3)."""

import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from revenant.engine import scan_project
from revenant.graveyard.server import create_app
from revenant.graveyard.versions import content_version

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROJECT = REPOSITORY_ROOT / "examples" / "candy_ledger"
PORT = 8666
TOKEN = "token-for-the-tests"
OWN_HOST = f"127.0.0.1:{PORT}"
DATA_ELEMENT = re.compile(r'<script type="application/json" id="revenant-data">(.*?)</script>', re.DOTALL)
ROUTES = [("GET", "/"), ("GET", "/api/layout"), ("GET", "/api/report"), ("POST", "/api/fix")]


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(PROJECT, PORT, TOKEN), base_url=f"http://{OWN_HOST}")


def request(client: TestClient, method: str, path: str, **headers: str):  # type: ignore[no-untyped-def]
    return client.request(method, path, headers=headers)


def test_every_route_refuses_a_host_that_is_not_its_own(client: TestClient) -> None:
    for host in (f"evil.example:{PORT}", f"127.0.0.1:{PORT + 1}"):
        for method, path in ROUTES:
            response = request(client, method, path, host=host, **{"x-revenant-token": TOKEN})

            assert response.status_code == 403, (host, method, path)


def test_the_page_answers_to_127_0_0_1_and_to_localhost(client: TestClient) -> None:
    assert request(client, "GET", "/", host=OWN_HOST).status_code == 200
    assert request(client, "GET", "/", host=f"localhost:{PORT}").status_code == 200


def test_a_foreign_origin_is_refused_on_the_fix_route_even_with_the_token(client: TestClient) -> None:
    response = request(client, "POST", "/api/fix", host=OWN_HOST, origin="http://evil.example", **{"x-revenant-token": TOKEN})

    assert response.status_code == 403


def test_a_missing_or_wrong_token_is_refused_on_the_fix_route(client: TestClient) -> None:
    missing = request(client, "POST", "/api/fix", host=OWN_HOST)
    wrong = request(client, "POST", "/api/fix", host=OWN_HOST, **{"x-revenant-token": "guess"})

    assert missing.status_code == 403
    assert wrong.status_code == 403


def test_the_server_origin_and_the_right_token_pass_the_checks(client: TestClient) -> None:
    response = request(client, "POST", "/api/fix", host=OWN_HOST, origin=f"http://{OWN_HOST}", **{"x-revenant-token": TOKEN})

    assert response.status_code == 400  # the checks pass; the empty body is then refused by the fix endpoint (task 3.3)
    assert "finding_id" in response.json()["message"]


def test_the_page_carries_the_token_and_findings_equal_a_scan_of_the_same_files(client: TestClient) -> None:
    response = request(client, "GET", "/", host=OWN_HOST)

    payload = json.loads(DATA_ELEMENT.search(response.text).group(1))  # type: ignore[union-attr]
    expected = scan_project(PROJECT).report.model_dump(mode="json")
    assert payload["live"] is True
    assert payload["token"] == TOKEN
    assert payload["version"] == content_version(PROJECT)
    assert payload["report"] == expected


def test_the_report_route_gives_the_version_and_the_same_findings(client: TestClient) -> None:
    response = request(client, "GET", "/api/report", host=OWN_HOST)

    assert response.status_code == 200
    assert response.json()["version"] == content_version(PROJECT)
    assert response.json()["report"] == scan_project(PROJECT).report.model_dump(mode="json")

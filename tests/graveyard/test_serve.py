"""`serve` and the `graveyard` command (spec-graveyard Requirements 9.1 to 9.3, 9.5, 14.2 and 14.3, task 3.4)."""

import socket
import sys
from pathlib import Path

import pytest
import uvicorn
from typer.testing import CliRunner

from revenant.cli import app

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROJECT = REPOSITORY_ROOT / "examples" / "candy_ledger"
runner = CliRunner()


def test_the_server_listens_on_127_0_0_1_only_on_the_default_port(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(uvicorn, "run", lambda application, **options: calls.append(options))
    monkeypatch.setattr("revenant.graveyard.server.socket.socket.bind", lambda self, address: None)

    result = runner.invoke(app, ["graveyard", str(PROJECT)])

    assert result.exit_code == 0, result.output
    assert calls == [{"host": "127.0.0.1", "port": 8666, "log_level": "warning"}]
    assert "http://127.0.0.1:8666/" in result.stderr


def test_the_port_option_is_passed_through(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(uvicorn, "run", lambda application, **options: calls.append(options))

    with socket.socket() as finder:
        finder.bind(("127.0.0.1", 0))
        free_port = finder.getsockname()[1]
    result = runner.invoke(app, ["graveyard", str(PROJECT), "--port", str(free_port)])

    assert result.exit_code == 0, result.output
    assert calls[0]["port"] == free_port
    assert calls[0]["host"] == "127.0.0.1"


def test_a_busy_port_exits_2_names_the_port_and_tries_no_other(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(uvicorn, "run", lambda *arguments, **options: calls.append(options))
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]

        result = runner.invoke(app, ["graveyard", str(PROJECT), "--port", str(port)])

    assert result.exit_code == 2
    assert str(port) in result.stderr
    assert calls == []


def test_without_the_graveyard_extra_the_command_prints_the_install_command_and_exits_2(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "revenant.graveyard.server", None)

    result = runner.invoke(app, ["graveyard", str(PROJECT)])

    assert result.exit_code == 2
    assert 'pip install "revenant[graveyard]"' in result.stderr

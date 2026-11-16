import ast
import shutil
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from revenant.cli import app as cli
from revenant.code_scanner.tags import attached_comment_tag, read_comment_tags, read_implements_imports, read_implements_tags
from revenant.engine import scan_project
from revenant.models import Status

EXAMPLE = Path(__file__).resolve().parents[2] / "examples" / "candy_ledger"
ENDPOINTS = {"/candies": {"post", "get"}, "/candies/{name}": {"get"}, "/candies/{name}/eat": {"post"}, "/stock": {"get"}}


def test_the_main_example_has_only_alive_findings_and_no_errors() -> None:
    report = scan_project(EXAMPLE).report

    assert report.errors == ()
    assert len(report.findings) == 7
    assert {finding.status for finding in report.findings} == {Status.ALIVE}
    assert report.summary.untraced == 0


def test_the_cli_exits_zero_on_the_main_example() -> None:
    result = CliRunner().invoke(cli, ["scan", str(EXAMPLE), "--show-alive"])

    assert result.exit_code == 0
    assert "#### ALIVE eat_candy" in result.stdout


def test_one_changed_default_gives_exactly_one_haunted_finding(tmp_path: Path) -> None:
    project = tmp_path / "candy_ledger"
    shutil.copytree(EXAMPLE, project, ignore=shutil.ignore_patterns("__pycache__"))
    routes = project / "candy_ledger" / "routes.py"
    original = routes.read_text(encoding="utf-8")
    routes.write_text(original.replace("amount: int = 1", "amount: int = 2"), encoding="utf-8")

    report = scan_project(project).report

    haunted = [finding for finding in report.findings if finding.status is Status.HAUNTED]
    assert [finding.subject for finding in haunted] == ["eat_candy"]
    assert haunted[0].severity.value == "low"
    assert [finding.status for finding in report.findings].count(Status.ALIVE) == 6
    assert CliRunner().invoke(cli, ["scan", str(project)]).exit_code == 1


def test_the_application_lists_every_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.syspath_prepend(str(EXAMPLE))
    for name in [name for name in sys.modules if name == "candy_ledger" or name.startswith("candy_ledger.")]:
        monkeypatch.delitem(sys.modules, name, raising=False)
    from candy_ledger.routes import app

    paths = app.openapi()["paths"]

    assert {path: set(methods) for path, methods in paths.items()} == {path: set(methods) for path, methods in ENDPOINTS.items()}


def test_the_example_uses_both_tag_forms_on_different_endpoints() -> None:
    routes = (EXAMPLE / "candy_ledger" / "routes.py").read_text(encoding="utf-8")
    module = ast.parse(routes)
    imports = read_implements_imports(module)
    comments = read_comment_tags(routes, "candy_ledger/routes.py")
    endpoints = [node for node in module.body if isinstance(node, ast.FunctionDef)]
    by_decorator = {node.name for node in endpoints if read_implements_tags(node.decorator_list, imports, "candy_ledger/routes.py").references}
    by_comment = {node.name for node in endpoints if attached_comment_tag(node, comments) is not None}

    assert by_comment == {"add_candy", "list_candies"}
    assert by_decorator == {"get_candy", "eat_candy", "stock_summary"}

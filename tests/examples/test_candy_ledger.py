import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest
from typer.testing import CliRunner

from revenant.cli import app
from revenant.engine import scan_project
from revenant.models import Status

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = Path("examples") / "candy_ledger"
SEEDED_DRIFT = REPOSITORY_ROOT / EXAMPLE / "SEEDED_DRIFT.md"
SEEDED_FINDINGS = [
    ("DEAD", "candy-ledger/REQ-4.1/stock_summary", "high"),
    ("GHOST", "ghost/candy_ledger/routes.py/_require/candy-ledger/REQ-9", "medium"),
    ("HAUNTED", "candy-ledger/REQ-1.1/CandyItem", "medium"),
    ("HAUNTED", "candy-ledger/REQ-3.1/eat_candy", "low"),
]
runner = CliRunner()


def extract_haunted(destination: Path) -> Path:
    """Extract examples/candy_ledger from the haunted branch with git archive, without switching branches."""
    archive = destination / "haunted.tar"
    completed = subprocess.run(
        ["git", "archive", "--format=tar", f"--output={archive}", "haunted", "examples/candy_ledger"],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        pytest.fail(
            "the haunted branch is missing, so the seeded-drift tests cannot run. Create it from main with "
            "`git branch haunted` after running the task 6.2 commit, or fetch it with `git fetch origin haunted:haunted`. "
            f"git said: {completed.stderr.strip()}"
        )
    extract_options = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
    with tarfile.open(archive) as tar:
        tar.extractall(destination / "extracted", **extract_options)
    return destination / "extracted" / EXAMPLE


def test_main_has_only_alive_findings_no_untraced_requirements_and_exits_zero() -> None:
    project = REPOSITORY_ROOT / EXAMPLE

    report = scan_project(project).report

    assert report.errors == () and report.warnings == ()
    assert {finding.status for finding in report.findings} == {Status.ALIVE}
    assert report.summary.untraced == 0
    assert runner.invoke(app, ["scan", str(project)]).exit_code == 0


def test_the_haunted_branch_gives_exactly_the_seeded_findings(tmp_path: Path) -> None:
    project = extract_haunted(tmp_path)

    report = scan_project(project).report

    assert report.errors == ()
    drift = [finding for finding in report.findings if finding.status is not Status.ALIVE]
    assert sorted((finding.status.value, finding.id, finding.severity.value) for finding in drift) == SEEDED_FINDINGS
    assert (report.summary.haunted, report.summary.dead, report.summary.ghost) == (2, 1, 1)
    assert report.summary.alive == 5
    assert report.summary.untraced == 0


def test_the_haunted_branch_exits_one(tmp_path: Path) -> None:
    project = extract_haunted(tmp_path)

    assert runner.invoke(app, ["scan", str(project)]).exit_code == 1


def test_seeded_drift_md_names_every_seeded_finding_id() -> None:
    text = SEEDED_DRIFT.read_text(encoding="utf-8")

    for _, finding_id, _ in SEEDED_FINDINGS:
        assert f"`{finding_id}`" in text


# The example's contract (contracts Requirement 8)

BREAK_AND_CALL = """
import sys
sys.path.insert(0, sys.argv[1])
from fastapi.testclient import TestClient
from candy_ledger.routes import app
from revenant.runtime import ContractViolation

client = TestClient(app)
client.post("/candies", json={"name": "toffee", "kind": "chewy", "count": 1})
try:
    client.post("/candies/toffee/eat", params={"amount": 3})
except ContractViolation as violation:
    print("VIOLATION", violation)
else:
    print("NO VIOLATION")
"""


def test_eat_candy_carries_the_req_3_1_contract_on_main() -> None:
    report = scan_project(REPOSITORY_ROOT / EXAMPLE).report

    assert [(item.requirement_id, item.kind.value, item.subject) for item in report.enforced] == [("candy-ledger/REQ-3.1", "ensures", "eat_candy")]


def test_breaking_the_guarantee_raises_the_violation_by_name_and_quotes_the_criterion(tmp_path: Path) -> None:
    copy = tmp_path / "candy_ledger_copy"
    shutil.copytree(REPOSITORY_ROOT / EXAMPLE, copy)
    routes = copy / "candy_ledger" / "routes.py"
    text = routes.read_text(encoding="utf-8")
    assert "max(0, item.count - amount)" in text
    routes.write_text(text.replace("max(0, item.count - amount)", "item.count - amount"), encoding="utf-8")

    completed = subprocess.run([sys.executable, "-c", BREAK_AND_CALL, str(copy)], capture_output=True, text=True, check=True)

    assert completed.stdout.strip() == (
        "VIOLATION candy-ledger/REQ-3.1 (postcondition of eat_candy): WHEN candy is eaten, THE ledger SHALL reduce the count "
        "of that item by the amount given, and SHALL never reduce it below zero."
    )


def test_the_unbroken_example_keeps_the_count_at_zero_without_a_violation(tmp_path: Path) -> None:
    completed = subprocess.run([sys.executable, "-c", BREAK_AND_CALL, str(REPOSITORY_ROOT / EXAMPLE)], capture_output=True, text=True, check=True)

    assert completed.stdout.strip() == "NO VIOLATION"

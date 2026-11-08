import subprocess
import sys

from typer.testing import CliRunner

from revenant.cli import app

runner = CliRunner()


def test_help_lists_scan_and_fix() -> None:
    result = runner.invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "scan" in result.output
    assert "fix" in result.output


def test_module_entry_point_runs_the_cli() -> None:
    completed = subprocess.run(
        [sys.executable, "-m", "revenant", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0
    assert "scan" in completed.stdout
    assert "fix" in completed.stdout

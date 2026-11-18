"""The layout stamp and the content version (spec-graveyard Requirements 10.4, 11.3 and 11.4)."""

import os
import shutil
from pathlib import Path

import pytest

from revenant.graveyard.versions import content_version, layout_stamp

SPEC = """### Requirement 1: Add

#### Acceptance Criteria

1. one
"""
CODE = 'from revenant.runtime import implements\n\n\n@implements("candy-ledger/REQ-1")\ndef add(name: str) -> None:\n    pass\n'


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / ".kiro" / "specs" / "candy-ledger").mkdir(parents=True)
    (root / ".kiro" / "specs" / "candy-ledger" / "requirements.md").write_text(SPEC, encoding="utf-8")
    (root / "routes.py").write_text(CODE, encoding="utf-8")
    (root / "README.md").write_text("not scanned\n", encoding="utf-8")
    return root


def touch(path: Path, seconds_later: int) -> None:
    status = os.stat(path)
    os.utime(path, ns=(status.st_atime_ns, status.st_mtime_ns + seconds_later * 1_000_000_000))


def test_the_stamp_is_stable_until_a_scanned_file_is_touched(project: Path) -> None:
    before = layout_stamp(project)

    assert layout_stamp(project) == before
    touch(project / "routes.py", 5)

    assert layout_stamp(project) != before


def test_the_stamp_changes_when_a_spec_file_is_touched_and_ignores_unscanned_files(project: Path) -> None:
    before = layout_stamp(project)

    touch(project / "README.md", 5)
    assert layout_stamp(project) == before

    touch(project / ".kiro" / "specs" / "candy-ledger" / "requirements.md", 5)
    assert layout_stamp(project) != before


def test_the_stamp_changes_when_a_scanned_file_is_added(project: Path) -> None:
    before = layout_stamp(project)

    (project / "extra.py").write_text("x = 1\n", encoding="utf-8")

    assert layout_stamp(project) != before


def test_the_content_version_changes_with_content_and_not_for_a_touch(project: Path) -> None:
    before = content_version(project)

    touch(project / "routes.py", 5)
    assert content_version(project) == before

    (project / "routes.py").write_text(CODE.replace("name: str", "name: int"), encoding="utf-8")
    assert content_version(project) != before


def test_both_values_ignore_the_absolute_path_of_the_project(project: Path, tmp_path: Path) -> None:
    elsewhere = tmp_path / "copy-of-the-project"
    shutil.copytree(project, elsewhere)  # copy2 keeps the modification times, so the stamps can match

    assert content_version(elsewhere) == content_version(project)
    assert layout_stamp(elsewhere) == layout_stamp(project)

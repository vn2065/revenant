import os
from pathlib import Path

import pytest

from revenant.fixes import applying
from revenant.fixes.applying import ApplyError, apply_fix_plan
from revenant.fixes.source_patching import content_sha256
from revenant.models import Direction, FixPlan, FixProposal

TARGET = "candy_ledger/routes.py"
BASE = "def add(a: int) -> None:\n    pass\n"
PATCHED = "def add(a: int, b: int) -> None:\n    pass\n"


def plan_for(base_text: str = BASE, patched_text: str = PATCHED) -> FixPlan:
    proposal = FixProposal(finding_id="candy-ledger/REQ-2.1/add", direction=Direction.CODE, target_file=TARGET, diff="", notes=())
    return FixPlan(proposal=proposal, patched_text=patched_text, base_sha256=content_sha256(base_text))


def write(root: Path, data: bytes) -> Path:
    target = root / TARGET
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def test_a_crlf_file_stays_crlf(tmp_path: Path) -> None:
    target = write(tmp_path, BASE.replace("\n", "\r\n").encode("utf-8"))

    returned = apply_fix_plan(tmp_path, plan_for())

    assert returned == target
    assert target.read_bytes() == PATCHED.replace("\n", "\r\n").encode("utf-8")


def test_an_lf_file_stays_lf(tmp_path: Path) -> None:
    target = write(tmp_path, BASE.encode("utf-8"))

    apply_fix_plan(tmp_path, plan_for())

    assert target.read_bytes() == PATCHED.encode("utf-8")


def test_a_byte_order_mark_is_kept(tmp_path: Path) -> None:
    target = write(tmp_path, b"\xef\xbb\xbf" + BASE.encode("utf-8"))

    apply_fix_plan(tmp_path, plan_for())

    assert target.read_bytes() == b"\xef\xbb\xbf" + PATCHED.encode("utf-8")


def test_a_file_changed_after_the_scan_is_refused_and_left_unchanged(tmp_path: Path) -> None:
    changed = "def add(z: str) -> None:\n    pass\n"
    target = write(tmp_path, changed.encode("utf-8"))

    with pytest.raises(ApplyError, match="changed after the scan"):
        apply_fix_plan(tmp_path, plan_for())

    assert target.read_bytes() == changed.encode("utf-8")


def test_a_file_with_mixed_line_endings_is_refused_and_left_unchanged(tmp_path: Path) -> None:
    mixed = b"def add(a: int) -> None:\r\n    pass\n"
    target = write(tmp_path, mixed)

    with pytest.raises(ApplyError, match="mixes LF and CRLF"):
        apply_fix_plan(tmp_path, plan_for())

    assert target.read_bytes() == mixed


def test_a_file_that_is_not_utf8_is_refused_and_left_unchanged(tmp_path: Path) -> None:
    data = b"\xff\xfe def add(a)"
    target = write(tmp_path, data)

    with pytest.raises(ApplyError, match="not UTF-8"):
        apply_fix_plan(tmp_path, plan_for())

    assert target.read_bytes() == data


def test_only_the_target_remains_in_its_folder_after_writing(tmp_path: Path) -> None:
    write(tmp_path, BASE.encode("utf-8"))
    before = sorted(path.name for path in (tmp_path / "candy_ledger").iterdir())

    apply_fix_plan(tmp_path, plan_for())

    assert sorted(path.name for path in (tmp_path / "candy_ledger").iterdir()) == before


def test_a_failed_replacement_leaves_the_original_and_no_temporary_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = write(tmp_path, BASE.encode("utf-8"))

    def refuse(source: str, destination: str) -> None:
        raise PermissionError("locked by another process")

    monkeypatch.setattr(applying.os, "replace", refuse)

    with pytest.raises(ApplyError, match="cannot write routes.py"):
        apply_fix_plan(tmp_path, plan_for())

    assert target.read_bytes() == BASE.encode("utf-8")
    assert sorted(path.name for path in target.parent.iterdir()) == ["routes.py"]
    assert not any(name.endswith(".revenant-tmp") for name in os.listdir(target.parent))

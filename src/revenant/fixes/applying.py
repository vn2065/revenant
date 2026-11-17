"""Write a fix plan to its file, keeping the file's encoding and line endings (Requirements 12.3 and 12.4).

A plan holds LF text. Before anything is written, the file on disk must still hash to the plan's
base hash, which the scan computed. The file's BOM and line endings then come back, and the text
goes to a temporary file in the same folder. That file replaces the target with `os.replace`, so
a failure leaves the target as it was. A file with mixed line endings is refused, because one
style would change lines that the fix does not touch.
"""

import os
import tempfile
from pathlib import Path

from revenant.fixes.source_patching import content_sha256
from revenant.models import FixPlan
from revenant.runtime import implements

BOM = "\ufeff"


class ApplyError(Exception):
    """The fix cannot be written, so the file is left as it was."""


@implements("drift-detector-core/REQ-12.3", "drift-detector-core/REQ-12.4")
def apply_fix_plan(project_root: Path, plan: FixPlan) -> Path:
    """Write the plan's text to its target file and return the target's path.

    Raises:
        ApplyError: the file cannot be read as UTF-8, has mixed or CR-only line endings, has changed since the scan,
            or cannot be written. In each case nothing is written.
    """
    relative = plan.proposal.target_file
    target = project_root / relative
    try:
        current = target.read_bytes().decode("utf-8")
    except OSError as error:
        raise ApplyError(f"cannot read {relative}: {error}") from error
    except UnicodeDecodeError as error:
        raise ApplyError(f"{relative} is not UTF-8, so Revenant will not write it.") from error
    has_bom = current.startswith(BOM)
    body = current[len(BOM) :] if has_bom else current
    newline = _newline_style(body, relative)
    if content_sha256(body.replace("\r\n", "\n")) != plan.base_sha256:
        raise ApplyError(f"{relative} changed after the scan. Scan again, then apply the new fix.")
    restored = plan.patched_text.replace("\n", newline)
    _replace_file(target, ((BOM if has_bom else "") + restored).encode("utf-8"))
    return target


def _newline_style(text: str, relative: str) -> str:
    """Return the newline that the file uses: LF, or CRLF when every line ends in CRLF."""
    if "\r" in text.replace("\r\n", ""):
        raise ApplyError(f"{relative} has CR-only line endings, so Revenant will not write it.")
    crlf = text.count("\r\n")
    if crlf == 0:
        return "\n"
    if crlf == text.count("\n"):
        return "\r\n"
    raise ApplyError(f"{relative} mixes LF and CRLF line endings, so Revenant will not write it.")


def _replace_file(target: Path, data: bytes) -> None:
    """Write `data` to a temporary file beside `target`, then swap it in. A failure removes the temporary file."""
    try:
        descriptor, temporary = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".revenant-tmp")
    except OSError as error:
        raise ApplyError(f"cannot create a temporary file beside {target.name}: {error}") from error
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
        os.replace(temporary, target)
    except OSError as error:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise ApplyError(f"cannot write {target.name}: {error}") from error

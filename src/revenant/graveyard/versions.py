"""Layout stamp and content version of a project (spec-graveyard Requirements 10.4, 11.3 and 11.4).

The files that a scan reads are the Python files under the project (as `discover_python_files`
finds them) and each spec's `requirements.md` and `design.md`. Both functions use relative paths
only, so the same project in another folder gives the same content version.
"""

import hashlib
import os
from pathlib import Path

from revenant.project import discover_python_files
from revenant.runtime import implements


def _scanned_files(project_root: Path) -> list[str]:
    """Return the relative paths of every file the scan reads, sorted."""
    paths = {Path(relative).as_posix() for relative in discover_python_files(project_root)}
    specs = project_root / ".kiro" / "specs"
    if specs.is_dir():
        for name in ("requirements.md", "design.md"):
            for path in specs.glob(f"*/{name}"):
                paths.add(path.relative_to(project_root).as_posix())
    return sorted(paths)


@implements("spec-graveyard/REQ-11.3", "spec-graveyard/REQ-11.4")
def layout_stamp(project_root: Path) -> str:
    """Return a SHA-256 over the sorted relative paths, sizes and modification times of the scanned files.

    The stamp changes when a file is added, removed, resized or touched. The page polls it, and a change
    means the page asks for a new report.
    """
    digest = hashlib.sha256()
    for relative in _scanned_files(project_root):
        status = os.stat(project_root / relative)
        digest.update(f"{relative}\t{status.st_size}\t{status.st_mtime_ns}\n".encode("utf-8"))
    return digest.hexdigest()


@implements("spec-graveyard/REQ-10.4")
def content_version(project_root: Path) -> str:
    """Return a SHA-256 over the relative paths and the contents of the scanned files.

    A change of content changes the version. A touch that leaves the bytes as they were does not.
    """
    digest = hashlib.sha256()
    for relative in _scanned_files(project_root):
        digest.update(relative.encode("utf-8") + b"\0")
        digest.update((project_root / relative).read_bytes() + b"\0")
    return digest.hexdigest()

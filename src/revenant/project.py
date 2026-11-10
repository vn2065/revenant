"""Find a project's specs and Python files, and read them.

This is the only module on the detection path that touches the file system. Everything it
returns is a function of file contents and relative paths, never of absolute paths, file
system order or the machine, so that reports stay byte-identical.

Text comes back with every line ending normalised to LF, bare CRs included, which matches
how Python's parser counts lines. Downstream code must split text on "\\n" only: never use
`str.splitlines()`, which also breaks on form feed, `\\u2028` and similar characters and
would shift line numbers away from those `ast` reports.
"""

import codecs
import os
from pathlib import Path

from revenant.models import ErrorKind, Location, ScanError, SourceFile
from revenant.runtime import implements

SPECS_FOLDER = ".kiro/specs"
EXCLUDED_DIRECTORY_NAMES = frozenset({"__pycache__", "venv", "node_modules", "build", "dist", "site-packages"})
TAG_MARKER = b"REQ-"
"""Every spec tag contains this text, so a Python file without it cannot hold a tag."""


@implements("drift-detector-core/REQ-1.1", "drift-detector-core/REQ-1.6")
def discover_specs(project_root: Path) -> list[str] | ScanError:
    """Return the names of the project's specs, sorted by code point.

    A spec is a direct subfolder of `.kiro/specs/` that contains a `requirements.md` file.
    """
    if not project_root.is_dir():
        return ScanError(kind=ErrorKind.DISCOVERY, message="The project folder does not exist or is not a folder.")
    specs_folder = project_root / SPECS_FOLDER
    if not specs_folder.is_dir():
        return ScanError(
            kind=ErrorKind.DISCOVERY,
            message="No .kiro/specs/ folder in the project. Revenant scans projects that contain Kiro specs.",
        )
    names = sorted(entry.name for entry in specs_folder.iterdir() if entry.is_dir() and (entry / "requirements.md").is_file())
    if not names:
        return ScanError(kind=ErrorKind.DISCOVERY, message="No spec in .kiro/specs/: no subfolder contains a requirements.md file.")
    return names


@implements("drift-detector-core/REQ-4.1", "drift-detector-core/REQ-4.2", "drift-detector-core/REQ-4.7", "drift-detector-core/REQ-15.1")
def discover_python_files(project_root: Path) -> list[str]:
    """Return the project's `.py` files as relative paths with `/` separators, sorted.

    Skips hidden directories, the directories in `EXCLUDED_DIRECTORY_NAMES`, and any
    subdirectory that contains its own `.kiro/specs/` folder, which is a separate project.
    The project root itself is always scanned.
    """
    found: list[str] = []
    for directory, subdirectories, file_names in os.walk(project_root):
        current = Path(directory)
        subdirectories[:] = [name for name in subdirectories if not _is_skipped_directory(current / name)]
        found.extend((current / name).relative_to(project_root).as_posix() for name in file_names if name.endswith(".py"))
    return sorted(found)


@implements("drift-detector-core/REQ-4.1", "drift-detector-core/REQ-4.2", "drift-detector-core/REQ-4.7", "drift-detector-core/REQ-15.1")
def read_source_file(project_root: Path, relative_path: str) -> SourceFile | ScanError | None:
    """Read a Python file, or return None if its bytes do not contain `REQ-`.

    A skipped file is never decoded or parsed, so it cannot cause an error.
    """
    data = _read_bytes(project_root, relative_path)
    if isinstance(data, ScanError):
        return data
    if TAG_MARKER not in data:
        return None
    return _decode(relative_path, data)


@implements("drift-detector-core/REQ-4.1", "drift-detector-core/REQ-4.2", "drift-detector-core/REQ-4.7", "drift-detector-core/REQ-15.1")
def read_spec_file(project_root: Path, relative_path: str) -> SourceFile | ScanError:
    """Read a spec file. Spec files are never pre-filtered."""
    data = _read_bytes(project_root, relative_path)
    if isinstance(data, ScanError):
        return data
    return _decode(relative_path, data)


@implements("drift-detector-core/REQ-2.8")
def read_optional_spec_file(project_root: Path, relative_path: str) -> SourceFile | ScanError | None:
    """Read a spec file that may be absent, such as design.md. Returns None if it does not exist."""
    if not (project_root / relative_path).exists():
        return None
    return read_spec_file(project_root, relative_path)


def _is_skipped_directory(path: Path) -> bool:
    name = path.name
    return name.startswith(".") or name in EXCLUDED_DIRECTORY_NAMES or (path / SPECS_FOLDER).is_dir()


def _read_bytes(project_root: Path, relative_path: str) -> bytes | ScanError:
    try:
        return (project_root / relative_path).read_bytes()
    except OSError as error:
        reason = error.strerror or type(error).__name__
        return ScanError(kind=ErrorKind.DISCOVERY, message=f"Cannot read {relative_path}: {reason}.")


def _decode(relative_path: str, data: bytes) -> SourceFile | ScanError:
    has_bom = data.startswith(codecs.BOM_UTF8)
    if has_bom:
        data = data[len(codecs.BOM_UTF8) :]
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as error:
        line = _normalise_line_endings(data[: error.start]).count(b"\n") + 1
        return ScanError(
            kind=ErrorKind.ENCODING,
            message=f"{relative_path} is not valid UTF-8: byte 0x{data[error.start]:02x} on line {line}. Revenant reads files as UTF-8.",
            location=Location(file=relative_path, line=line),
        )
    if "\r\n" in text:
        newline = "\r\n"
    elif "\r" in text:
        newline = "\r"
    else:
        newline = "\n"
    return SourceFile(path=relative_path, text=text.replace("\r\n", "\n").replace("\r", "\n"), newline=newline, has_bom=has_bom)


def _normalise_line_endings(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")

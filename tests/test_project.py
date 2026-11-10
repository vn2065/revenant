import ast
import codecs
import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant import project
from revenant.models import ErrorKind, Location, ScanError, SourceFile
from revenant.project import (
    EXCLUDED_DIRECTORY_NAMES,
    discover_python_files,
    discover_specs,
    read_optional_spec_file,
    read_source_file,
    read_spec_file,
)
from revenant.runtime import REQUIREMENTS_ATTRIBUTE

SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src" / "revenant"
PROJECT_FILE = SOURCE_ROOT / "project.py"
PROJECT_FUNCTIONS = ["discover_specs", "discover_python_files", "read_source_file", "read_spec_file", "read_optional_spec_file"]


def write(root: Path, relative_path: str, content: bytes | str = b"") -> Path:
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)
    return path


def make_spec(root: Path, name: str) -> None:
    write(root, f".kiro/specs/{name}/requirements.md", "# Requirements Document\n")


def assert_no_absolute_path(error: ScanError, root: Path) -> None:
    for form in (str(root), root.as_posix(), str(root.resolve())):
        assert form not in error.message


# discover_specs (1.1, 1.6)


def test_specs_are_direct_subfolders_with_requirements_sorted_by_code_point(tmp_path: Path) -> None:
    for name in ("candy-ledger", "a-spec", "Zed", "2026-plan"):
        make_spec(tmp_path, name)
    write(tmp_path, ".kiro/specs/drafts/notes.md", "no requirements here")
    write(tmp_path, ".kiro/specs/loose-file.md", "not a folder")
    (tmp_path / ".kiro/specs/folder-named-requirements/requirements.md").mkdir(parents=True)
    write(tmp_path, ".kiro/specs/too-deep/inner/requirements.md", "nested one level too deep")

    assert discover_specs(tmp_path) == ["2026-plan", "Zed", "a-spec", "candy-ledger"]


def test_missing_project_folder_is_a_discovery_error(tmp_path: Path) -> None:
    error = discover_specs(tmp_path / "missing")

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.DISCOVERY
    assert error.location is None
    assert_no_absolute_path(error, tmp_path)


def test_project_path_that_is_a_file_is_a_discovery_error(tmp_path: Path) -> None:
    error = discover_specs(write(tmp_path, "not-a-folder.txt"))

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.DISCOVERY


def test_missing_specs_folder_is_a_discovery_error(tmp_path: Path) -> None:
    write(tmp_path, "app.py")

    error = discover_specs(tmp_path)

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.DISCOVERY
    assert ".kiro/specs/" in error.message
    assert_no_absolute_path(error, tmp_path)


def test_specs_path_that_is_a_file_is_a_discovery_error(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs", "a file, not a folder")

    error = discover_specs(tmp_path)

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.DISCOVERY
    assert "No .kiro/specs/ folder" in error.message


@pytest.mark.parametrize("contents", [[], ["drafts/notes.md"], ["loose.md"]], ids=["empty", "folder-without-requirements", "file-only"])
def test_specs_folder_without_a_spec_is_a_discovery_error(tmp_path: Path, contents: list[str]) -> None:
    (tmp_path / ".kiro/specs").mkdir(parents=True)
    for relative in contents:
        write(tmp_path / ".kiro/specs", relative, "text")

    error = discover_specs(tmp_path)

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.DISCOVERY
    assert "requirements.md" in error.message


# discover_python_files (4.1, 4.2)


def test_python_files_are_found_recursively_as_sorted_relative_posix_paths(tmp_path: Path) -> None:
    for relative in ("scripts/tool.py", "app.py", "pkg/sub/module.py", "pkg/__init__.py", "pkg/sub/__init__.py"):
        write(tmp_path, relative)

    found = discover_python_files(tmp_path)

    assert found == ["app.py", "pkg/__init__.py", "pkg/sub/__init__.py", "pkg/sub/module.py", "scripts/tool.py"]
    assert all("\\" not in path for path in found)


def test_results_are_sorted_by_code_point_not_walk_or_file_system_order(tmp_path: Path) -> None:
    # os.walk lists a folder's files before its subfolders, and NTFS sorts names without
    # regard to case; both orders differ from a code-point sort here.
    for relative in ("z.py", "a/x.py", "B.py", "a.py", "m/B.py", "m/a.py"):
        write(tmp_path, relative)

    assert discover_python_files(tmp_path) == ["B.py", "a.py", "a/x.py", "m/B.py", "m/a.py", "z.py"]


def test_excluded_directory_names_are_exactly_those_of_requirement_4_1() -> None:
    assert EXCLUDED_DIRECTORY_NAMES == {"__pycache__", "venv", "node_modules", "build", "dist", "site-packages"}


@pytest.mark.parametrize("skipped", sorted(EXCLUDED_DIRECTORY_NAMES | {".git", ".venv", ".hidden", ".kiro", ".tox"}))
def test_excluded_and_hidden_directories_are_skipped_at_any_depth(tmp_path: Path, skipped: str) -> None:
    write(tmp_path, "keep.py")
    write(tmp_path, f"{skipped}/top.py")
    write(tmp_path, f"pkg/{skipped}/deep.py")
    write(tmp_path, f"pkg/{skipped}/inner/deeper.py")
    write(tmp_path, "pkg/kept.py")

    assert discover_python_files(tmp_path) == ["keep.py", "pkg/kept.py"]


def test_directories_with_similar_names_are_not_skipped(tmp_path: Path) -> None:
    names = ["builder", "builds", "venvs", "my_venv", "distro", "site_packages", "node_module", "Build", "pycache", "_private"]
    for name in names:
        write(tmp_path, f"{name}/module.py")

    assert discover_python_files(tmp_path) == sorted(f"{name}/module.py" for name in names)


def test_nested_projects_are_skipped_but_a_folder_with_only_kiro_settings_is_not(tmp_path: Path) -> None:
    make_spec(tmp_path, "main")
    write(tmp_path, "app.py")
    write(tmp_path, "examples/candy_ledger/.kiro/specs/candy-ledger/requirements.md", "# Requirements\n")
    write(tmp_path, "examples/candy_ledger/app.py")
    write(tmp_path, "examples/candy_ledger/pkg/routes.py")
    write(tmp_path, "examples/readme_example.py")
    (tmp_path / "empty_project/.kiro/specs").mkdir(parents=True)
    write(tmp_path, "empty_project/script.py")
    write(tmp_path, "tools/.kiro/settings/mcp.json", "{}")
    write(tmp_path, "tools/helper.py")

    assert discover_python_files(tmp_path) == ["app.py", "examples/readme_example.py", "tools/helper.py"]


@pytest.mark.parametrize("root_name", [".hidden-project", "build", "venv"])
def test_the_project_root_is_scanned_whatever_its_name(tmp_path: Path, root_name: str) -> None:
    root = tmp_path / root_name
    make_spec(root, "main")
    write(root, "app.py")

    assert discover_python_files(root) == ["app.py"]


def test_only_files_ending_in_py_are_listed(tmp_path: Path) -> None:
    for name in ("a.py", "b.pyi", "c.txt", "d.py.bak", "py", "e.pyw", ".hidden.py", "f.PY"):
        write(tmp_path, name)
    (tmp_path / "folder.py").mkdir()

    assert discover_python_files(tmp_path) == [".hidden.py", "a.py"]


def test_a_relative_project_root_gives_the_same_paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(tmp_path, "pkg/module.py")
    write(tmp_path, "app.py")
    monkeypatch.chdir(tmp_path)

    assert discover_python_files(Path(".")) == ["app.py", "pkg/module.py"]
    assert discover_python_files(Path(".")) == discover_python_files(tmp_path)


def test_a_missing_root_has_no_python_files(tmp_path: Path) -> None:
    assert discover_python_files(tmp_path / "missing") == []


directory_names = st.sampled_from(["src", "pkg", "sub", "builder", "build", "dist", "venv", ".git", ".venv", "node_modules", "site-packages", "__pycache__"])
file_names = st.sampled_from(["a.py", "b.py", "c.txt", "d.pyi", ".e.py"])


@settings(max_examples=60, deadline=None)
@given(
    files=st.lists(st.tuples(st.lists(directory_names, max_size=3), file_names).map(lambda parts: "/".join([*parts[0], parts[1]])), max_size=8),
    nested_projects=st.lists(st.lists(directory_names, min_size=1, max_size=2).map("/".join), max_size=2),
)
def test_discovery_agrees_with_an_oracle_of_the_rules(files: list[str], nested_projects: list[str]) -> None:
    def included(relative_path: str) -> bool:
        *directories, name = relative_path.split("/")
        if not name.endswith(".py"):
            return False
        for depth, directory in enumerate(directories, start=1):
            if directory.startswith(".") or directory in EXCLUDED_DIRECTORY_NAMES:
                return False
            if "/".join(directories[:depth]) in nested_projects:
                return False
        return True

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        for relative_path in files:
            write(root, relative_path)
        for nested in nested_projects:
            (root / nested / ".kiro" / "specs").mkdir(parents=True, exist_ok=True)

        assert discover_python_files(root) == sorted({path for path in files if included(path)})


# read_source_file: the REQ- pre-filter (4.6, 4.7)


def test_a_python_file_without_the_marker_is_skipped(tmp_path: Path) -> None:
    write(tmp_path, "plain.py", "x = 1\n")

    assert read_source_file(tmp_path, "plain.py") is None


@pytest.mark.parametrize(
    "content",
    [
        b"def broken(:\n",
        b"\xff\xfe\x00 not utf-8 \x80\x81\n",
        b"print 'python 2 syntax'\n",
        b"# req-1 is lower case\n",
        b"# R E Q - 1 is spaced out\n",
        "REQ-1".encode("utf-16"),
        b"",
    ],
    ids=["syntax-error", "not-utf-8", "python-2", "lower-case", "spaced", "utf-16", "empty"],
)
def test_files_without_the_marker_are_skipped_even_when_broken(tmp_path: Path, content: bytes) -> None:
    write(tmp_path, "skipped.py", content)

    assert read_source_file(tmp_path, "skipped.py") is None


def test_a_file_without_the_marker_is_never_decoded(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_if_decoded(relative_path: str, data: bytes) -> None:
        raise AssertionError(f"{relative_path} was decoded although it has no REQ- marker")

    monkeypatch.setattr(project, "_decode", fail_if_decoded)
    write(tmp_path, "plain.py", b"\xff not utf-8 and no marker\n")

    assert read_source_file(tmp_path, "plain.py") is None


def test_a_tagged_utf8_file_is_read_in_full(tmp_path: Path) -> None:
    text = '# spec: REQ-1\ndef greet() -> str:\n    return "caf\u00e9 \U0001f383"\n'
    write(tmp_path, "pkg/app.py", text)

    assert read_source_file(tmp_path, "pkg/app.py") == SourceFile(path="pkg/app.py", text=text, newline="\n", has_bom=False)


def test_a_marker_anywhere_in_the_bytes_counts(tmp_path: Path) -> None:
    write(tmp_path, "docstring.py", '"""Mentions REQ- in prose only."""\n')

    assert isinstance(read_source_file(tmp_path, "docstring.py"), SourceFile)


def test_a_broken_tagged_file_is_still_returned_for_the_parser_to_report(tmp_path: Path) -> None:
    write(tmp_path, "broken.py", "# spec: REQ-1\ndef broken(:\n")

    result = read_source_file(tmp_path, "broken.py")

    assert isinstance(result, SourceFile)
    assert result.text == "# spec: REQ-1\ndef broken(:\n"


@pytest.mark.parametrize("bom, separator", [(False, b"\n"), (False, b"\r\n"), (True, b"\n"), (False, b"\r")], ids=["lf", "crlf", "bom", "bare-cr"])
def test_a_tagged_non_utf8_file_is_an_encoding_error_at_the_bad_line(tmp_path: Path, bom: bool, separator: bytes) -> None:
    lines = [b"# spec: REQ-1", b"name = 'caf\xe9'", b"x = 1", b""]
    write(tmp_path, "legacy.py", (codecs.BOM_UTF8 if bom else b"") + separator.join(lines))

    error = read_source_file(tmp_path, "legacy.py")

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.ENCODING
    assert error.location == Location(file="legacy.py", line=2)
    assert "legacy.py" in error.message
    assert "UTF-8" in error.message
    assert "0xe9" in error.message
    assert_no_absolute_path(error, tmp_path)


# Line endings and BOM (15.1), for both readers.

READERS = [read_source_file, read_spec_file]


@pytest.mark.parametrize("reader", READERS, ids=lambda reader: reader.__name__)
@pytest.mark.parametrize(
    "raw, newline, has_bom",
    [
        (b"a = 'REQ-1'\nb = 2\n", "\n", False),
        (b"a = 'REQ-1'\r\nb = 2\r\n", "\r\n", False),
        (codecs.BOM_UTF8 + b"a = 'REQ-1'\nb = 2\n", "\n", True),
        (codecs.BOM_UTF8 + b"a = 'REQ-1'\r\nb = 2\r\n", "\r\n", True),
        (b"a = 'REQ-1'\rb = 2\r", "\r", False),
        (b"a = 'REQ-1'\r\nb = 2\n", "\r\n", False),
    ],
    ids=["lf", "crlf", "bom-lf", "bom-crlf", "bare-cr", "mixed"],
)
def test_line_endings_and_bom_are_recorded_and_text_is_normalised(
    tmp_path: Path, reader, raw: bytes, newline: str, has_bom: bool  # type: ignore[no-untyped-def]
) -> None:
    write(tmp_path, "file.py", raw)

    result = reader(tmp_path, "file.py")

    assert isinstance(result, SourceFile)
    assert result.text == "a = 'REQ-1'\nb = 2\n"
    assert result.newline == newline
    assert result.has_bom is has_bom


def test_only_one_bom_is_removed(tmp_path: Path) -> None:
    write(tmp_path, "file.md", codecs.BOM_UTF8 + codecs.BOM_UTF8 + b"text\n")

    result = read_spec_file(tmp_path, "file.md")

    assert isinstance(result, SourceFile)
    assert result.has_bom is True
    assert result.text == "\ufefftext\n"


line_text = st.text(alphabet=st.characters(exclude_characters="\r\n\ufeff", exclude_categories=("Cs",)), max_size=20)


@settings(deadline=None)
@given(lines=st.lists(line_text, min_size=1, max_size=6), separator=st.sampled_from(["\n", "\r\n", "\r"]), bom=st.booleans(), trailing=st.booleans())
def test_any_line_ending_style_reads_to_the_same_text(lines: list[str], separator: str, bom: bool, trailing: bool) -> None:
    content = separator.join(lines) + (separator if trailing else "")
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        write(root, "spec.md", (codecs.BOM_UTF8 if bom else b"") + content.encode("utf-8"))

        result = read_spec_file(root, "spec.md")

    assert isinstance(result, SourceFile)
    assert result.text == "\n".join(lines) + ("\n" if trailing else "")
    assert result.newline == (separator if len(lines) > 1 or trailing else "\n")
    assert result.has_bom is bom


@settings(deadline=None)
@given(data=st.binary(max_size=40), insert_marker=st.booleans(), position=st.integers(min_value=0, max_value=40))
def test_the_pre_filter_skips_exactly_the_files_without_the_marker(data: bytes, insert_marker: bool, position: int) -> None:
    if insert_marker:
        data = data[:position] + b"REQ-" + data[position:]
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        write(root, "module.py", data)

        result = read_source_file(root, "module.py")

    if b"REQ-" not in data:
        assert result is None
        return
    body = data.removeprefix(codecs.BOM_UTF8)
    try:
        body.decode("utf-8")
        decodes = True
    except UnicodeDecodeError:
        decodes = False
    assert isinstance(result, SourceFile) is decodes
    assert (isinstance(result, ScanError) and result.kind is ErrorKind.ENCODING) is not decodes


# read_spec_file


def test_spec_files_are_not_pre_filtered(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/s/design.md", "# Design\n\nNo tags here.\n")

    assert read_spec_file(tmp_path, ".kiro/specs/s/design.md") == SourceFile(
        path=".kiro/specs/s/design.md", text="# Design\n\nNo tags here.\n", newline="\n", has_bom=False
    )


def test_a_non_utf8_spec_file_is_an_encoding_error(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/s/requirements.md", b"# Requirements\n\n1. caf\xe9\n")

    error = read_spec_file(tmp_path, ".kiro/specs/s/requirements.md")

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.ENCODING
    assert error.location == Location(file=".kiro/specs/s/requirements.md", line=3)


# read_optional_spec_file (2.8)


def test_a_missing_optional_spec_file_is_none(tmp_path: Path) -> None:
    assert read_optional_spec_file(tmp_path, ".kiro/specs/s/design.md") is None


def test_an_existing_optional_spec_file_is_read_like_any_spec_file(tmp_path: Path) -> None:
    write(tmp_path, ".kiro/specs/s/design.md", b"\xef\xbb\xbf# Design\r\n")

    assert read_optional_spec_file(tmp_path, ".kiro/specs/s/design.md") == read_spec_file(tmp_path, ".kiro/specs/s/design.md")


@pytest.mark.parametrize("problem", ["folder", "not-utf-8"])
def test_an_optional_spec_file_that_exists_but_cannot_be_read_is_an_error(tmp_path: Path, problem: str) -> None:
    if problem == "folder":
        (tmp_path / "design.md").mkdir()
    else:
        write(tmp_path, "design.md", b"\xff")

    error = read_optional_spec_file(tmp_path, "design.md")

    assert isinstance(error, ScanError)
    assert error.kind is (ErrorKind.DISCOVERY if problem == "folder" else ErrorKind.ENCODING)


# Unreadable files


@pytest.mark.parametrize("reader", READERS, ids=lambda reader: reader.__name__)
def test_a_missing_file_is_a_discovery_error_without_absolute_paths(tmp_path: Path, reader) -> None:  # type: ignore[no-untyped-def]
    error = reader(tmp_path, "pkg/missing.py")

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.DISCOVERY
    assert "pkg/missing.py" in error.message
    assert_no_absolute_path(error, tmp_path)


@pytest.mark.parametrize("reader", READERS, ids=lambda reader: reader.__name__)
def test_a_folder_in_place_of_a_file_is_a_discovery_error(tmp_path: Path, reader) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "folder.py").mkdir()

    error = reader(tmp_path, "folder.py")

    assert isinstance(error, ScanError)
    assert error.kind is ErrorKind.DISCOVERY


# Design conformance and tags


@pytest.mark.parametrize("name", PROJECT_FUNCTIONS)
def test_function_matches_its_design_declaration_and_carries_its_design_ids(name: str, design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces[name]
    implemented = next(node for node in ast.parse(PROJECT_FILE.read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == name)
    expected_tag = tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert [ast.unparse(decorator) for decorator in implemented.decorator_list] == [f"implements({', '.join(repr(tag) for tag in expected_tag)})"]
    assert vars(globals()[name])[REQUIREMENTS_ATTRIBUTE] == expected_tag


def test_no_other_detection_path_module_touches_the_file_system() -> None:
    file_system_calls = {"open", "read_text", "read_bytes", "write_text", "write_bytes", "iterdir", "glob", "rglob", "walk", "scandir", "listdir"}
    offenders = []
    for package in ("spec_parser", "code_scanner", "drift"):
        for module in sorted((SOURCE_ROOT / package).glob("*.py")):
            for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
                if isinstance(node, ast.Call):
                    name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
                    # `ast.walk` traverses a parse tree in memory; it is not file system access.
                    is_parse_tree_walk = isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "ast"
                    if name in file_system_calls and not is_parse_tree_walk:
                        offenders.append(f"{module.relative_to(SOURCE_ROOT).as_posix()}:{node.lineno} {name}")

    assert offenders == []

import shutil
import subprocess
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant.fixes.unified_diff import unified_diff

NO_NEWLINE = "\\ No newline at end of file\n"
GIT_AVAILABLE = shutil.which("git") is not None


def join_lines(lines: list[str], final_newline: bool) -> str:
    return "\n".join(lines) + ("\n" if final_newline else "")


def assert_git_accepts(repository: Path, before: str, after: str) -> None:
    target = repository / "pkg" / "module.py"
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(before.encode("utf-8"))
    patch = repository / "change.diff"
    patch.write_bytes(unified_diff("pkg/module.py", before, after).encode("utf-8"))

    result = subprocess.run(
        ["git", "apply", "--check", "change.diff"],
        cwd=repository,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr


@pytest.fixture(scope="module")
def git_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    repository = tmp_path_factory.mktemp("repository")
    subprocess.run(["git", "init", "-q", str(repository)], check=True, capture_output=True)
    return repository


# Headers and context (11.4)


def test_the_headers_name_the_relative_path_with_a_and_b_prefixes() -> None:
    diff = unified_diff("examples/candy_ledger/candy_ledger/routes.py", "a\n", "b\n")

    assert diff.split("\n")[:2] == [
        "--- a/examples/candy_ledger/candy_ledger/routes.py",
        "+++ b/examples/candy_ledger/candy_ledger/routes.py",
    ]


@pytest.mark.parametrize("path", ["/etc/routes.py", "C:/routes.py", "C:\\routes.py", "pkg\\routes.py"])
def test_an_absolute_path_or_a_path_with_backslashes_is_refused(path: str) -> None:
    with pytest.raises(ValueError, match="relative"):
        unified_diff(path, "a\n", "b\n")


def test_three_lines_of_context_surround_each_change() -> None:
    before = "".join(f"line {number}\n" for number in range(1, 21))
    after = before.replace("line 10\n", "changed\n")

    diff = unified_diff("p.py", before, after)

    assert diff.split("\n")[2:] == [
        "@@ -7,7 +7,7 @@",
        " line 7",
        " line 8",
        " line 9",
        "-line 10",
        "+changed",
        " line 11",
        " line 12",
        " line 13",
        "",
    ]


def test_the_diff_uses_lf_line_endings_only() -> None:
    diff = unified_diff("p.py", "a\nb\n", "a\nc\n")

    assert "\r" not in diff
    assert diff.endswith("\n")


def test_a_last_line_without_a_newline_gets_the_no_newline_marker() -> None:
    assert unified_diff("p.py", "a\nb", "a\nc") == (
        "--- a/p.py\n+++ b/p.py\n@@ -1,2 +1,2 @@\n a\n-b\n" + NO_NEWLINE + "+c\n" + NO_NEWLINE
    )


def test_a_file_that_gains_its_final_newline_is_a_change_with_the_marker() -> None:
    assert unified_diff("p.py", "a", "a\n") == "--- a/p.py\n+++ b/p.py\n@@ -1 +1 @@\n-a\n" + NO_NEWLINE + "+a\n"


def test_equal_texts_give_an_empty_diff() -> None:
    assert unified_diff("p.py", "a\nb\n", "a\nb\n") == ""


# Git accepts the diffs (11.4)


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git is not installed")
@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("def add(\n    name: str,\n) -> None:\n    return None\n", "def add(name: str, count: int = 1) -> None:\n    return None\n"),
        ("a\nb\nc\n", "a\nB\nc\n"),
        ("a\n\nb\n", "a\n\nB\n"),
        ("a\nb", "a\nc"),
        ("a", "a\n"),
        ("a\nb\n", "a\nb"),
    ],
)
def test_a_generated_diff_passes_git_apply_check(git_repository: Path, before: str, after: str) -> None:
    assert_git_accepts(git_repository, before, after)


@pytest.mark.skipif(not GIT_AVAILABLE, reason="git is not installed")
@settings(deadline=None, max_examples=30)
@given(
    st.lists(st.sampled_from(["a", "b", "c = 1", "d: int"]), min_size=1, max_size=6),
    st.booleans(),
    st.lists(st.sampled_from(["a", "b", "c = 1", "d: int"]), min_size=1, max_size=6),
    st.booleans(),
)
def test_generated_pairs_of_texts_give_diffs_that_git_apply_accepts(
    git_repository: Path,
    before_lines: list[str],
    before_newline: bool,
    after_lines: list[str],
    after_newline: bool,
) -> None:
    """Git runs are slow, so this property uses 30 examples in every profile."""
    before = join_lines(before_lines, before_newline)
    after = join_lines(after_lines, after_newline)
    if before == after:
        assert unified_diff("pkg/module.py", before, after) == ""
        return

    assert_git_accepts(git_repository, before, after)

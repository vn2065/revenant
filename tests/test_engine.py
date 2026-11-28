import ast
import hashlib
import json
import socket
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from revenant import engine
from revenant.engine import FixRefused, find_fix_plan, fix_finding, requirement_titles, scan_project
from revenant.fixes.proposals import FixError
from revenant.models import Direction, ErrorKind, FindingKind, FixPlan, FixProposal, Location, Report, Requirement, ScanResult, Spec, Status, Summary, WarningKind
from revenant.report.json_report import render_json
from revenant.report.markdown_report import render_markdown
from revenant.runtime import REQUIREMENTS_ATTRIBUTE
from revenant.engine import scan_project as scan_project_function

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
MATCHING_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n'
PACKAGES = ("spec_parser", "code_scanner", "drift")
NETWORK_MODULES = {"socket", "http", "urllib", "requests", "httpx", "openai", "anthropic", "ssl"}


def digests(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_a_matching_project_has_only_alive_findings_and_no_errors(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = scan_project(candy_project())

    assert result.report.errors == ()
    assert [(finding.status, finding.id) for finding in result.report.findings] == [(Status.ALIVE, "candy-ledger/REQ-2.1/add_candy")]
    assert result.report.summary.alive == 1 and result.report.summary.haunted == 0


def test_a_changed_default_gives_one_haunted_finding_with_both_locations(candy_project) -> None:  # type: ignore[no-untyped-def]
    changed = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n'
    result = scan_project(candy_project(code=changed))

    (finding,) = result.report.findings
    assert finding.status is Status.HAUNTED
    assert finding.severity.value == "low"
    assert finding.spec_location is not None and finding.spec_location.file == ".kiro/specs/candy-ledger/design.md"
    assert finding.code_location is not None and finding.code_location.file == "candy_ledger/routes.py"
    assert result.report.summary.haunted == 1


def test_a_project_without_specs_gives_errors_only(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")

    result = scan_project(tmp_path)

    assert [error.kind for error in result.report.errors] == [ErrorKind.DISCOVERY]
    assert result.report.findings == ()
    assert result.report.summary.alive == 0


def test_a_broken_design_gives_errors_and_no_findings_even_for_correct_code(candy_project) -> None:  # type: ignore[no-untyped-def]
    broken = candy_project(design="## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(:\n```\n")

    result = scan_project(broken)

    assert [error.kind for error in result.report.errors] == [ErrorKind.DESIGN_SYNTAX]
    assert result.report.findings == ()


def test_a_broken_tagged_file_gives_errors_and_no_findings(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = scan_project(candy_project(code="# REQ-2.1 is mentioned\ndef broken(:\n"))

    assert [error.kind for error in result.report.errors] == [ErrorKind.PYTHON_SYNTAX]
    assert result.report.findings == ()


def test_a_plain_reference_defined_by_two_specs_is_an_error(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project()
    (root / ".kiro/specs/archive").mkdir(parents=True)
    (root / ".kiro/specs/archive/requirements.md").write_text("### Requirement 2: Old\n\n#### Acceptance Criteria\n\n1. old rule\n", encoding="utf-8")

    result = scan_project(root)

    assert [error.kind for error in result.report.errors] == [ErrorKind.AMBIGUOUS_REFERENCE]
    assert result.report.findings == ()


def test_findings_are_sorted_by_spec_requirement_number_and_name(candy_project) -> None:  # type: ignore[no-untyped-def]
    requirements = "### Requirement 2: Add\n\n#### Acceptance Criteria\n\n1. one\n\n### Requirement 10: Late\n\n#### Acceptance Criteria\n\n1. ten\n"
    design = (
        "## Interfaces\n\nImplements: REQ-10.1\n\n```python\ndef zeta() -> None: ...\n```\n\n"
        "Implements: REQ-2.1\n\n```python\ndef beta() -> None: ...\ndef alpha() -> None: ...\n```\n"
    )
    code = (
        'from revenant.runtime import implements\n\n\n@implements("REQ-10.1")\ndef zeta() -> None:\n    pass\n\n\n'
        '@implements("REQ-2.1")\ndef beta() -> None:\n    pass\n\n\n@implements("REQ-2.1")\ndef alpha() -> None:\n    pass\n'
    )
    root = candy_project(code=code, design=design, requirements=requirements)

    result = scan_project(root)

    assert [finding.subject for finding in result.report.findings] == ["alpha", "beta", "zeta"]


def test_scanning_twice_gives_equal_reports(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project()

    assert scan_project(root).report == scan_project(root).report


def test_scanning_never_writes_to_the_project(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code='from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n')
    before = digests(root)

    scan_project(root)

    assert digests(root) == before


def test_a_scan_succeeds_with_no_network(candy_project, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    def refuse(self, address) -> None:  # type: ignore[no-untyped-def]
        raise OSError("network access is not allowed during a scan")

    monkeypatch.setattr(socket.socket, "connect", refuse)

    assert scan_project(candy_project()).report.errors == ()


@pytest.mark.parametrize("package", PACKAGES)
def test_the_detection_path_imports_no_network_or_llm_module(package: str) -> None:
    for module in sorted((REPOSITORY_ROOT / "src" / "revenant" / package).rglob("*.py")):
        for node in ast.walk(ast.parse(module.read_text(encoding="utf-8"))):
            names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) else []
            for name in names:
                assert name.split(".")[0] not in NETWORK_MODULES, f"{module.name} imports {name}"


def test_find_fix_plan_returns_none_when_the_scan_has_no_plans(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = scan_project(candy_project())

    assert find_fix_plan(result, "candy-ledger/REQ-2.1/add_candy", Direction.CODE) is None


def test_find_fix_plan_matches_both_the_finding_and_the_direction() -> None:
    finding_id = "candy-ledger/REQ-2.1/add_candy"

    def plan(direction: Direction, target: str) -> FixPlan:
        proposal = FixProposal(finding_id=finding_id, direction=direction, target_file=target, diff="")
        return FixPlan(proposal=proposal, patched_text="", base_sha256="0" * 64)

    spec_plan, code_plan = plan(Direction.SPEC, ".kiro/specs/candy-ledger/design.md"), plan(Direction.CODE, "candy_ledger/routes.py")
    result = ScanResult(report=Report(tool_version="0.1.0", summary=Summary()), fix_plans=(spec_plan, code_plan))

    assert find_fix_plan(result, finding_id, Direction.SPEC) is spec_plan
    assert find_fix_plan(result, finding_id, Direction.CODE) is code_plan
    assert find_fix_plan(result, "candy-ledger/REQ-9/other", Direction.CODE) is None


def test_scan_project_matches_its_design_declaration_and_carries_its_design_ids(design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = design_interfaces["scan_project"]
    implemented = next(node for node in ast.parse((REPOSITORY_ROOT / "src/revenant/engine.py").read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "scan_project")

    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(scan_project_function)[REQUIREMENTS_ATTRIBUTE] == tuple(f"drift-detector-core/{requirement_id}" for requirement_id in design_ids)


DRIFTED_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n'
FIX_FINDING_ID = "candy-ledger/REQ-2.1/add_candy"


def test_fix_finding_without_apply_returns_the_code_plan_and_writes_nothing(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    before = digests(root)
    plan = fix_finding(root, FIX_FINDING_ID, Direction.CODE, apply=False)
    assert plan.proposal.target_file == "candy_ledger/routes.py"
    assert "+def add_candy(name: str, count: int = 1) -> None:" in plan.proposal.diff
    assert digests(root) == before


def test_fix_finding_with_apply_writes_the_patched_text_and_a_fresh_scan_is_alive(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    plan = fix_finding(root, FIX_FINDING_ID, Direction.CODE, apply=True)
    assert (root / plan.proposal.target_file).read_text(encoding="utf-8") == plan.patched_text
    rescan = scan_project(root).report
    assert rescan.summary.haunted == 0 and rescan.summary.alive == 1


def test_fix_finding_refuses_an_unknown_id_and_writes_nothing(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)
    before = digests(root)
    with pytest.raises(FixRefused, match="no finding has the ID `candy-ledger/REQ-9/nothing`"):
        fix_finding(root, "candy-ledger/REQ-9/nothing", Direction.CODE, apply=True)
    assert digests(root) == before


def test_fix_finding_refuses_a_finding_that_is_not_haunted(candy_project) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(FixRefused, match="is ALIVE, and only HAUNTED findings have a fix"):
        fix_finding(candy_project(), FIX_FINDING_ID, Direction.CODE, apply=True)


def test_fix_finding_refuses_a_direction_without_a_proposal_and_gives_the_hint(candy_project) -> None:  # type: ignore[no-untyped-def]
    design = "# Design Document\n\n## Interfaces\n\nImplements: REQ-2.1\n\n```python\nclass Candy(BaseModel):\n    name: str\n```\n"
    code = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\nclass Candy:\n    pass\n'
    root = candy_project(code=code, design=design)
    with pytest.raises(FixRefused, match="no code fix is available for `candy-ledger/REQ-2.1/Candy`. No code proposal: `Candy` is not a model"):
        fix_finding(root, "candy-ledger/REQ-2.1/Candy", Direction.CODE, apply=False)


def test_fix_finding_refuses_when_the_scan_has_errors_and_carries_them(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE, design="## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(:\n```\n")
    with pytest.raises(FixRefused) as refused:
        fix_finding(root, FIX_FINDING_ID, Direction.CODE, apply=True)
    assert len(refused.value.errors) >= 1
    assert str(refused.value) == "the scan reports errors, so no fix is offered."


def test_fix_finding_refuses_when_the_write_fails(candy_project, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=DRIFTED_CODE)

    def refuse_write(project_root: Path, plan: FixPlan) -> Path:
        raise engine.ApplyError("candy_ledger/routes.py changed after the scan. Scan again, then apply the new fix.")

    monkeypatch.setattr(engine, "apply_fix_plan", refuse_write)
    with pytest.raises(FixRefused, match="changed after the scan"):
        fix_finding(root, FIX_FINDING_ID, Direction.CODE, apply=True)


def test_fix_finding_matches_its_design_declaration_and_carries_its_design_ids(mcp_server_design_interfaces) -> None:  # type: ignore[no-untyped-def]
    declared, design_ids = mcp_server_design_interfaces["fix_finding"]
    implemented = next(node for node in ast.parse((REPOSITORY_ROOT / "src/revenant/engine.py").read_text(encoding="utf-8")).body if isinstance(node, ast.FunctionDef) and node.name == "fix_finding")
    assert ast.unparse(implemented.args) == ast.unparse(declared.args)
    assert ast.unparse(implemented.returns) == ast.unparse(declared.returns)  # type: ignore[arg-type]
    assert vars(fix_finding)[REQUIREMENTS_ATTRIBUTE] == tuple(f"mcp-server/{requirement_id}" for requirement_id in design_ids)


def test_a_declaration_without_code_is_dead_and_counted_in_the_summary(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = scan_project(candy_project(code="x = 1\n"))

    (finding,) = result.report.findings
    assert finding.status is Status.DEAD
    assert finding.id == "candy-ledger/REQ-2.1/add_candy"
    assert finding.code_location is None
    assert finding.hint is not None and "add_candy" in finding.hint
    assert result.report.summary.dead == 1
    assert result.report.summary.untraced == 0


def test_a_requirement_that_nothing_reaches_is_counted_as_untraced_without_a_finding(candy_project) -> None:  # type: ignore[no-untyped-def]
    requirements = "### Requirement 2: Add\n\n#### Acceptance Criteria\n\n1. one\n\n### Requirement 3: Unused\n\n#### Acceptance Criteria\n\n1. never linked\n"

    result = scan_project(candy_project(requirements=requirements))

    assert [finding.id for finding in result.report.findings] == ["candy-ledger/REQ-2.1/add_candy"]
    assert result.report.summary.untraced == 1
    assert result.report.summary.untraced_requirements == ("candy-ledger/REQ-3",)


def test_a_requirement_that_only_tags_reach_is_alive_without_a_declaration(candy_project) -> None:  # type: ignore[no-untyped-def]
    design = "# Design\n\n## Interfaces\n\nNo interfaces yet.\n"
    code = 'from revenant.runtime import implements\n\n\n@implements("REQ-3")\ndef audit() -> None:\n    pass\n'
    requirements = "### Requirement 2: Add\n\n#### Acceptance Criteria\n\n1. one\n\n### Requirement 3: Audit\n\n#### Acceptance Criteria\n\n1. logged\n"

    result = scan_project(candy_project(code=code, design=design, requirements=requirements))

    assert [(finding.status, finding.id) for finding in result.report.findings] == [(Status.ALIVE, "candy-ledger/REQ-3")]
    assert result.report.summary.alive == 1
    assert result.report.summary.untraced_requirements == ("candy-ledger/REQ-2",)


def test_a_tag_that_no_spec_defines_is_a_ghost_in_the_summary(candy_project) -> None:  # type: ignore[no-untyped-def]
    code = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n\n\n@implements("REQ-7")\ndef helper() -> None:\n    pass\n'

    result = scan_project(candy_project(code=code))

    assert sorted((finding.status.value, finding.subject) for finding in result.report.findings) == [("ALIVE", "add_candy"), ("GHOST", "helper")]
    assert result.report.summary.alive == 1
    assert result.report.summary.ghost == 1


def test_a_comment_tag_pairs_a_declaration_like_a_decorator_does(candy_project) -> None:  # type: ignore[no-untyped-def]
    code = "# spec: REQ-2.1\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n"

    result = scan_project(candy_project(code=code))

    assert [(finding.status, finding.id) for finding in result.report.findings] == [(Status.ALIVE, "candy-ledger/REQ-2.1/add_candy")]
    assert result.report.summary.untraced == 0


# Unattached spec comments (3.8, Requirement 19)

# The comment on line 9 is followed by a blank line, so it does not attach to `helper`.
WARNED_HELPER_CODE = (
    "from revenant.runtime import implements\n"
    "\n"
    "\n"
    '@implements("REQ-2.1")\n'
    "def add_candy(name: str, count: int = 1) -> None:\n"
    "    pass\n"
    "\n"
    "\n"
    "# spec: REQ-2.1\n"
    "\n"
    "def helper() -> None:\n"
    "    pass\n"
)


def test_a_warned_comment_changes_neither_the_findings_nor_the_summary(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=WARNED_HELPER_CODE)
    warned = scan_project(root)
    (root / "candy_ledger" / "routes.py").write_text(WARNED_HELPER_CODE.replace("# spec: REQ-2.1\n", ""), encoding="utf-8")
    plain = scan_project(root)

    assert plain.report.warnings == ()
    assert warned.report.findings == plain.report.findings
    assert warned.report.summary == plain.report.summary
    assert [(warning.location.line, warning.definition) for warning in warned.report.warnings] == [(9, "helper")]


def test_a_dead_declaration_whose_definition_follows_a_warned_comment_names_the_comment(candy_project) -> None:  # type: ignore[no-untyped-def]
    design = (
        "# Design Document\n\n## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(name: str, count: int = 1) -> None: ...\n```\n\n"
        "Implements: REQ-2.1\n\n```python\ndef helper() -> None: ...\n```\n"
    )

    result = scan_project(candy_project(code=WARNED_HELPER_CODE, design=design))

    (dead,) = [finding for finding in result.report.findings if finding.status is Status.DEAD]
    assert dead.subject == "helper"
    assert dead.hint is not None
    assert dead.hint.endswith(" A `# spec:` comment at candy_ledger/routes.py:9 is not attached to it: a blank line or other code separates it from the definition.")
    assert "\n" not in dead.hint


def test_warnings_do_not_change_the_errors_or_the_absence_of_findings(candy_project) -> None:  # type: ignore[no-untyped-def]
    # The file must keep a REQ- tag in both versions, or the pre-filter would skip it.
    tag_error_code = (
        'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass\n\n\n'
        "@implements(name_from_variable)\ndef broken() -> None:\n    pass\n"
    )
    root = candy_project(code=tag_error_code + "# spec: REQ-2.1\n\ndef helper() -> None:\n    pass\n")
    with_comment = scan_project(root).report
    (root / "candy_ledger" / "routes.py").write_text(tag_error_code, encoding="utf-8")
    without_comment = scan_project(root).report

    assert [error.kind for error in with_comment.errors] == [ErrorKind.TAG]
    assert with_comment.errors == without_comment.errors
    assert with_comment.findings == ()
    assert [warning.location.line for warning in with_comment.warnings] == [12]


def test_warnings_are_sorted_by_file_and_then_line(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=WARNED_HELPER_CODE)
    (root / "candy_ledger" / "models.py").write_text("# spec: REQ-2.1\n\nclass Kept: ...\n", encoding="utf-8")

    result = scan_project(root)

    assert [(warning.location.file, warning.location.line) for warning in result.report.warnings] == [
        ("candy_ledger/models.py", 1),
        ("candy_ledger/routes.py", 9),
    ]


# Trailing comments (3.13, 3.14, 19.6, task 3.10)

# The comment on line 6 sits at the end of a body line, so it warns and is not a tag.
TRAILING_BODY_CODE = (
    'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 1) -> None:\n    pass  # spec: REQ-2.1\n'
)


def test_a_trailing_warning_changes_neither_the_findings_nor_the_summary(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=TRAILING_BODY_CODE)
    warned = scan_project(root)
    (root / "candy_ledger" / "routes.py").write_text(TRAILING_BODY_CODE.replace("  # spec: REQ-2.1", ""), encoding="utf-8")
    plain = scan_project(root)

    assert plain.report.warnings == ()
    assert warned.report.findings == plain.report.findings
    assert warned.report.summary == plain.report.summary
    assert [(warning.kind, warning.location.line, warning.definition) for warning in warned.report.warnings] == [
        (WarningKind.TRAILING_COMMENT, 6, None)
    ]


def test_a_trailing_tag_on_a_def_line_pairs_its_declaration_with_no_warning(candy_project) -> None:  # type: ignore[no-untyped-def]
    code = "def add_candy(name: str, count: int = 1) -> None:  # spec: REQ-2.1\n    pass\n"

    result = scan_project(candy_project(code=code))

    assert [(finding.status, finding.id) for finding in result.report.findings] == [(Status.ALIVE, "candy-ledger/REQ-2.1/add_candy")]
    assert result.report.warnings == ()


CHANGED_DEFAULT_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n'


def test_a_haunted_finding_carries_a_code_and_a_spec_proposal_with_their_plans(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = scan_project(candy_project(code=CHANGED_DEFAULT_CODE))

    (finding,) = result.report.findings
    code_proposal, spec_proposal = finding.fixes
    assert code_proposal.direction is Direction.CODE
    assert code_proposal.target_file == "candy_ledger/routes.py"
    assert spec_proposal.direction is Direction.SPEC
    assert spec_proposal.target_file == ".kiro/specs/candy-ledger/design.md"
    code_plan = find_fix_plan(result, finding.id, Direction.CODE)
    spec_plan = find_fix_plan(result, finding.id, Direction.SPEC)
    assert code_plan is not None and code_plan.proposal == code_proposal
    assert spec_plan is not None and spec_plan.proposal == spec_proposal
    assert "def add_candy(name: str, count: int = 1) -> None:" in code_plan.patched_text
    assert "def add_candy(name: str, count: int = 10) -> None:" in spec_plan.patched_text
    assert result.fix_plans == (code_plan, spec_plan)


RENAMED_CODE = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add(name: str, count: int = 1) -> None:\n    pass\n'


def test_a_rename_taken_from_the_spec_proposal_gives_an_alive_finding_with_the_new_id(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=RENAMED_CODE)
    result = scan_project(root)
    (finding,) = result.report.findings
    assert finding.status is Status.HAUNTED
    spec_plan = find_fix_plan(result, finding.id, Direction.SPEC)
    assert spec_plan is not None

    (root / ".kiro/specs/candy-ledger/design.md").write_text(spec_plan.patched_text, encoding="utf-8")

    rescanned = scan_project(root).report
    assert [(item.status, item.id) for item in rescanned.findings] == [(Status.ALIVE, "candy-ledger/REQ-2.1/add")]


def test_only_haunted_findings_carry_proposals(candy_project) -> None:  # type: ignore[no-untyped-def]
    design = "# Design Document\n\n## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(name: str, count: int = 1) -> None: ...\ndef eat_candy(name: str) -> None: ...\n```\n"
    code = MATCHING_CODE + '\n\n@implements("REQ-7")\ndef helper() -> None:\n    pass\n'

    result = scan_project(candy_project(code=code, design=design))

    assert sorted((finding.status.value, finding.subject) for finding in result.report.findings) == [
        ("ALIVE", "add_candy"),
        ("DEAD", "eat_candy"),
        ("GHOST", "helper"),
    ]
    assert all(finding.fixes == () for finding in result.report.findings)
    assert result.fix_plans == ()


def test_a_layout_without_a_code_proposal_gets_a_hint_instead(candy_project) -> None:  # type: ignore[no-untyped-def]
    design = "# Design Document\n\n## Interfaces\n\nImplements: REQ-2.1\n\n```python\nclass Candy(BaseModel):\n    name: str\n```\n"
    code = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\nclass Candy:\n    pass\n'

    result = scan_project(candy_project(code=code, design=design))

    (finding,) = result.report.findings
    assert finding.status is Status.HAUNTED
    assert finding.fixes == ()
    assert finding.hint is not None and finding.hint.startswith("No code proposal: `Candy` is not a model")
    assert result.fix_plans == ()


def test_a_proposal_that_fails_its_own_check_is_an_internal_error_with_nothing_else(candy_project, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    def failing_plans(finding, pairing, design, code):  # type: ignore[no-untyped-def]
        raise FixError("forced for the test")

    monkeypatch.setattr(engine, "propose_fixes", failing_plans)

    result = scan_project(candy_project(code=CHANGED_DEFAULT_CODE))

    assert [error.kind for error in result.report.errors] == [ErrorKind.INTERNAL]
    assert "forced for the test" in result.report.errors[0].message
    assert result.report.findings == () and result.fix_plans == ()


def test_reports_with_proposals_are_byte_identical_across_runs(candy_project) -> None:  # type: ignore[no-untyped-def]
    root = candy_project(code=CHANGED_DEFAULT_CODE)

    assert render_json(scan_project(root).report) == render_json(scan_project(root).report)
    assert render_markdown(scan_project(root).report) == render_markdown(scan_project(root).report)


def test_the_markdown_report_shows_the_proposal_as_a_diff_block(candy_project) -> None:  # type: ignore[no-untyped-def]
    markdown = render_markdown(scan_project(candy_project(code=CHANGED_DEFAULT_CODE)).report)

    assert "```diff" in markdown
    assert "--- a/candy_ledger/routes.py" in markdown
    assert "+def add_candy(name: str, count: int = 1) -> None:" in markdown


# Property tests: order independence and ID stability (Requirements 5.5, 10.3, 15.1, 15.3)

ORDER_REQUIREMENTS = "### Requirement 2: Add candy\n\n#### Acceptance Criteria\n\n1. WHEN candy is added, THE ledger SHALL store it.\n"
ORDER_DESIGN = "# Design Document\n\n## Interfaces\n\nImplements: REQ-2.1\n\n```python\ndef add_candy(name: str, count: int = 1) -> None: ...\n```\n"
ORDER_FILES = ("candy_ledger/routes.py", "candy_ledger/extra_one.py", "candy_ledger/extra_two.py")
EXTRA_ONE = 'from revenant.runtime import implements\n\n\n@implements("REQ-7")\ndef helper_one() -> None:\n    pass\n'
EXTRA_TWO = 'from revenant.runtime import implements\n\n\n@implements("REQ-8")\ndef helper_two() -> None:\n    pass\n'
HAUNTED_ROUTES = 'from revenant.runtime import implements\n\n\n@implements("REQ-2.1")\ndef add_candy(name: str, count: int = 10) -> None:\n    pass\n'


def write_project(root: Path, routes: str, extras: dict[str, str]) -> Path:
    (root / ".kiro/specs/candy-ledger").mkdir(parents=True, exist_ok=True)
    (root / ".kiro/specs/candy-ledger/requirements.md").write_text(ORDER_REQUIREMENTS, encoding="utf-8")
    (root / ".kiro/specs/candy-ledger/design.md").write_text(ORDER_DESIGN, encoding="utf-8")
    (root / "candy_ledger").mkdir(exist_ok=True)
    (root / "candy_ledger/routes.py").write_text(routes, encoding="utf-8")
    for name, text in extras.items():
        (root / name).write_text(text, encoding="utf-8")
    return root


@pytest.fixture(scope="module")
def multi_file_project(tmp_path_factory) -> Path:  # type: ignore[no-untyped-def]
    return write_project(
        tmp_path_factory.mktemp("order"),
        MATCHING_CODE,
        {"candy_ledger/extra_one.py": EXTRA_ONE, "candy_ledger/extra_two.py": EXTRA_TWO},
    )


@settings(deadline=None)
@given(st.permutations(ORDER_FILES))
def test_the_json_report_is_identical_whatever_order_the_files_are_discovered_in(multi_file_project: Path, order: tuple[str, ...]) -> None:
    expected = render_json(scan_project(multi_file_project).report)

    with patch.object(engine, "discover_python_files", lambda root: list(order)):
        assert render_json(scan_project(multi_file_project).report) == expected


@pytest.fixture(scope="module")
def stable_project(tmp_path_factory) -> tuple[Path, list[str]]:  # type: ignore[no-untyped-def]
    root = write_project(tmp_path_factory.mktemp("stable"), HAUNTED_ROUTES, {})
    return root, sorted(finding.id for finding in scan_project(root).report.findings)


@settings(deadline=None)
@given(st.integers(min_value=0, max_value=4), st.booleans())
def test_blank_lines_and_unrelated_functions_keep_every_finding_id(stable_project: tuple[Path, list[str]], blank_lines: int, add_unrelated: bool) -> None:
    root, baseline_ids = stable_project
    unrelated = "\n\ndef unrelated() -> int:\n    return 0\n" if add_unrelated else ""
    (root / "candy_ledger/routes.py").write_text("\n" * blank_lines + HAUNTED_ROUTES + unrelated, encoding="utf-8")

    report = scan_project(root).report

    assert sorted(finding.id for finding in report.findings) == baseline_ids
    assert report.errors == ()


def test_each_finding_has_its_kind_and_the_report_has_the_titles_of_titled_requirements(candy_project) -> None:  # type: ignore[no-untyped-def]
    requirements = "### Requirement 2: Add candy\n\n#### Acceptance Criteria\n\n1. one\n\n### Requirement 3: Eat candy\n\n#### Acceptance Criteria\n\n1. eaten\n"

    result = scan_project(candy_project(requirements=requirements))

    assert [finding.kind for finding in result.report.findings] == [FindingKind.FUNCTION]
    assert result.report.requirement_titles == {"candy-ledger/REQ-2": "Add candy", "candy-ledger/REQ-3": "Eat candy"}


def test_a_report_with_errors_has_no_requirement_titles(candy_project) -> None:  # type: ignore[no-untyped-def]
    result = scan_project(candy_project(requirements="### Requirement 2: Add candy\n\n### Requirement One: Broken\n"))

    assert result.report.errors
    assert result.report.findings == ()
    assert result.report.requirement_titles == {}


def test_requirement_titles_are_keyed_by_qualified_id_in_sorted_order_and_leave_out_untitled_requirements() -> None:
    def requirement(number: int, title: str | None) -> Requirement:
        return Requirement(number=number, title=title, location=Location(file="requirements.md", line=number))

    specs = [
        Spec(name="zeta", requirements=(requirement(1, "Zeta one"),)),
        Spec(name="alpha", requirements=(requirement(5, "Alpha five"), requirement(2, None), requirement(3, "Alpha three"))),
    ]

    titles = requirement_titles(specs)

    assert list(titles) == ["alpha/REQ-3", "alpha/REQ-5", "zeta/REQ-1"]
    assert titles == {"alpha/REQ-3": "Alpha three", "alpha/REQ-5": "Alpha five", "zeta/REQ-1": "Zeta one"}


def test_the_json_report_carries_the_kind_of_each_finding_and_the_requirement_titles(candy_project) -> None:  # type: ignore[no-untyped-def]
    requirements = "### Requirement 2: Add candy\n\n#### Acceptance Criteria\n\n1. one\n"

    payload = json.loads(render_json(scan_project(candy_project(requirements=requirements)).report))

    assert payload["findings"][0]["kind"] == "function"
    assert payload["requirement_titles"] == {"candy-ledger/REQ-2": "Add candy"}


# Contracts in the report (drift-detector-core Requirement 22, contracts Requirement 6)

CONTRACT_CODE = (
    "from revenant.runtime import ensures, implements\n\n\n"
    '@implements("REQ-2.1")\n'
    '@ensures("REQ-2.1", lambda result, **_: True)\n'
    "def add_candy(name: str, count: int = 1) -> None:\n    pass\n\n\n"
    '@ensures("REQ-9", lambda result, **_: True)\n'
    "def stray() -> None:\n    pass\n"
)


def test_resolved_contracts_are_listed_as_enforced_and_an_unknown_id_is_a_ghost(candy_project) -> None:  # type: ignore[no-untyped-def]
    report = scan_project(candy_project(code=CONTRACT_CODE)).report

    assert [(item.requirement_id, item.kind.value, item.subject, item.location.line) for item in report.enforced] == [
        ("candy-ledger/REQ-2.1", "ensures", "add_candy", 5)
    ]
    assert sorted((finding.status.value, finding.subject) for finding in report.findings) == [("ALIVE", "add_candy"), ("GHOST", "stray")]
    assert json.loads(render_json(report))["enforced"][0]["requirement_id"] == "candy-ledger/REQ-2.1"
    assert "ENFORCED: 1 criterion by contracts (candy-ledger/REQ-2.1)" in render_markdown(report)


def test_a_contract_alone_traces_its_requirement(candy_project) -> None:  # type: ignore[no-untyped-def]
    design = "# Design\n\n## Interfaces\n\nNo interfaces yet.\n"
    code = 'from revenant.runtime import ensures\n\n\n@ensures("REQ-2.1", lambda result, **_: True)\ndef audit() -> None:\n    pass\n'
    requirements = "### Requirement 2: Add\n\n#### Acceptance Criteria\n\n1. one\n"

    report = scan_project(candy_project(code=code, design=design, requirements=requirements)).report

    assert [(finding.status.value, finding.id) for finding in report.findings] == [("ALIVE", "candy-ledger/REQ-2")]
    assert report.summary.untraced == 0


def test_a_report_with_errors_has_no_enforced_list(candy_project) -> None:  # type: ignore[no-untyped-def]
    report = scan_project(candy_project(code=CONTRACT_CODE + "\ndef broken(:\n")).report

    assert report.errors and report.enforced == ()


def test_without_contracts_the_markdown_has_no_enforced_line(candy_project) -> None:  # type: ignore[no-untyped-def]
    assert "ENFORCED" not in render_markdown(scan_project(candy_project(code=MATCHING_CODE)).report)

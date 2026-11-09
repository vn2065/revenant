"""Parse a Kiro `requirements.md` into `Requirement` models.

Requirement IDs come from the numbers written in the file: `### Requirement N` is `REQ-N`,
and the criterion numbered M under its `#### Acceptance Criteria` heading is `REQ-N.M`.

The parser never guesses. A line that looks like structure but is malformed, such as
`### Requirement One` or a bulleted criterion, is a `spec_syntax` error, because silently
ignoring it would surface later as a misleading GHOST or UNTRACED result.
"""

import re
from dataclasses import dataclass, field

from revenant.models import Criterion, ErrorKind, Location, Requirement, ScanError
from revenant.runtime import implements

_HEADING = re.compile(r"(#{1,6})(?:[ \t]|$)")
_REQUIREMENT_HEADING = re.compile(r"### Requirement (\d+)(?::[ \t]*(.*?))?[ \t]*", re.ASCII)
# Malformed requirement headings: any level-3 heading that starts with the word
# "requirement", or a heading at any level where that word is followed by a number.
_REQUIREMENT_LIKE_LEVEL_3_HEADING = re.compile(r"###[ \t]*requirement(?![a-z])", re.IGNORECASE)
_NUMBERED_REQUIREMENT_LIKE_HEADING = re.compile(r"#{1,6}[ \t]*requirement[ \t]*\d", re.IGNORECASE)
# Not a Markdown heading (no space after the hashes), but clearly meant as one.
_UNSPACED_REQUIREMENT_HEADING = re.compile(r"#{1,6}requirement(?![a-z])", re.IGNORECASE)
_CRITERIA_HEADING = re.compile(r"#### Acceptance Criteria[ \t]*")
_CRITERIA_LIKE_HEADING = re.compile(r"#{1,6}[ \t]*acceptance[ \t]+criteria", re.IGNORECASE)
_CRITERIA_LIKE_LABEL = re.compile(r"[*_ \t]*acceptance[ \t]+criteria[*_: \t]*", re.IGNORECASE)
_CRITERION = re.compile(r"(\d+)\.(?:[ \t]+(.*))?", re.ASCII)
# Unicode digits on purpose: `٣. x` is not a criterion, so it is reported, not absorbed.
_OTHER_LIST_ITEM = re.compile(r"(?:[-*+]|\d+[.)])(?:[ \t]|$)|\d+\.\S")
_USER_STORY = re.compile(r"\*\*User Story(?::\*\*|\*\*:)[ \t]*(.*)")
_FENCE_OPEN = re.compile(r" {0,3}(`{3,}|~{3,})")
_COMMENT_OPEN = "<!--"
_COMMENT_CLOSE = "-->"

_HEADING_FORM = "`### Requirement N` or `### Requirement N: Title`"


@dataclass
class _CriterionDraft:
    number: int
    line: int
    parts: list[str]


@dataclass
class _RequirementDraft:
    number: int
    title: str | None
    line: int
    keep: bool
    story_parts: list[str] = field(default_factory=list)
    criteria: list[_CriterionDraft] = field(default_factory=list)
    criterion_lines: dict[int, int] = field(default_factory=dict)


@implements(
    "drift-detector-core/REQ-1.2",
    "drift-detector-core/REQ-1.3",
    "drift-detector-core/REQ-1.4",
    "drift-detector-core/REQ-1.5",
)
def parse_requirements(text: str, file: str) -> tuple[list[Requirement], list[ScanError]]:
    """Parse requirements.md text, normalised to LF, into requirements in file order.

    `file` is the path reported in locations and errors.
    """
    return _Parser(file).parse(text)


class _Parser:
    def __init__(self, file: str) -> None:
        self.file = file
        self.requirements: list[Requirement] = []
        self.errors: list[ScanError] = []
        self.requirement_lines: dict[int, int] = {}
        self.current: _RequirementDraft | None = None
        self.in_criteria = False
        self.in_story = False
        self.item: _CriterionDraft | None = None
        self.after_blank = False

    def parse(self, text: str) -> tuple[list[Requirement], list[ScanError]]:
        fence: str | None = None
        fence_line = 0
        comment_line = 0
        in_comment = False
        for number, raw_line in enumerate(text.split("\n"), start=1):
            line = raw_line.removesuffix("\r")
            if fence is not None:
                if _closes_fence(line, fence):
                    fence = None
                continue
            if in_comment:
                in_comment = _COMMENT_CLOSE not in line
                continue
            opening = _FENCE_OPEN.match(line)
            if opening:
                fence, fence_line = opening.group(1), number
                self._block_boundary()
                continue
            stripped = line.lstrip()
            if stripped.startswith(_COMMENT_OPEN):
                in_comment = _COMMENT_CLOSE not in stripped[len(_COMMENT_OPEN) :]
                comment_line = number
                self._block_boundary()
                continue
            self._line(line, number)
        self._finish_requirement()
        if fence is not None:
            self._error(fence_line, f"The code block opened on line {fence_line} is never closed.")
        if in_comment:
            self._error(comment_line, f"The HTML comment opened on line {comment_line} is never closed.")
        # Errors are already in line order: an unclosed block is reported at its opening
        # line, and nothing after that line is read.
        return self.requirements, self.errors

    def _block_boundary(self) -> None:
        """A code block or comment ends any user story or criterion text before it, as in Markdown."""
        self.in_story = False
        self.item = None
        self.after_blank = False

    def _line(self, line: str, number: int) -> None:
        if not line.strip():
            self.in_story = False
            self.after_blank = True
            return
        # A heading may be indented by up to three spaces, as in Markdown.
        unindented = line.lstrip(" ")
        heading = _HEADING.match(unindented) if len(line) - len(unindented) <= 3 else None
        if heading:
            self._heading(unindented, number, level=len(heading.group(1)))
            return
        if _UNSPACED_REQUIREMENT_HEADING.match(unindented):
            self.in_story = False
            self.item = None
            self._finish_requirement()
            self._error(number, f"This line looks like a requirement heading but is not in the form {_HEADING_FORM}.")
            return
        if self.current is None:
            return
        if _CRITERIA_LIKE_LABEL.fullmatch(line):
            self.in_story = False
            self.item = None
            self._error(number, "This line looks like an acceptance criteria heading but is not exactly `#### Acceptance Criteria`.")
            return
        if not self.in_criteria:
            self._story_line(line)
            return
        self._criteria_line(line, number)
        self.after_blank = False

    def _heading(self, line: str, number: int, level: int) -> None:
        self.in_story = False
        self.item = None
        self.after_blank = False
        self.in_criteria = False
        requirement = _REQUIREMENT_HEADING.fullmatch(line)
        if requirement:
            self._finish_requirement()
            self._start_requirement(int(requirement.group(1)), requirement.group(2) or None, number)
        elif _REQUIREMENT_LIKE_LEVEL_3_HEADING.match(line) or _NUMBERED_REQUIREMENT_LIKE_HEADING.match(line):
            self._finish_requirement()
            self._error(number, f"This heading looks like a requirement heading but is not in the form {_HEADING_FORM}.")
        elif _CRITERIA_HEADING.fullmatch(line):
            self.in_criteria = self.current is not None
        elif _CRITERIA_LIKE_HEADING.match(line) and self.current is not None:
            self._error(number, "This heading looks like an acceptance criteria heading but is not exactly `#### Acceptance Criteria`.")
        elif level <= 3:
            self._finish_requirement()

    def _story_line(self, line: str) -> None:
        assert self.current is not None
        story = _USER_STORY.fullmatch(line.strip())
        if story:
            self.current.story_parts.append(story.group(1).strip())
            self.in_story = True
        elif self.in_story:
            self.current.story_parts.append(line.strip())

    def _criteria_line(self, line: str, number: int) -> None:
        assert self.current is not None
        criterion = _CRITERION.fullmatch(line)
        if criterion:
            self._start_criterion(int(criterion.group(1)), (criterion.group(2) or "").strip(), number)
        elif not line[0].isspace() and _OTHER_LIST_ITEM.match(line):
            self.item = None
            self._error(number, "Acceptance criteria must be a numbered list with items in the form `N. text`.")
        elif self.item is not None and (not self.after_blank or line[0].isspace()):
            self.item.parts.append(line.strip())
        else:
            self.item = None

    def _start_requirement(self, requirement_number: int, title: str | None, number: int) -> None:
        first_line = self.requirement_lines.get(requirement_number)
        if first_line is not None:
            self._error(number, f"Requirement {requirement_number} is defined twice, on lines {first_line} and {number}.")
        else:
            self.requirement_lines[requirement_number] = number
        self.current = _RequirementDraft(number=requirement_number, title=title, line=number, keep=first_line is None)

    def _start_criterion(self, criterion_number: int, text: str, number: int) -> None:
        assert self.current is not None
        first_line = self.current.criterion_lines.get(criterion_number)
        if first_line is not None:
            self.item = None
            self._error(
                number,
                f"Requirement {self.current.number} has two acceptance criteria numbered {criterion_number}, on lines {first_line} and {number}.",
            )
            return
        self.current.criterion_lines[criterion_number] = number
        self.item = _CriterionDraft(number=criterion_number, line=number, parts=[text])
        self.current.criteria.append(self.item)

    def _finish_requirement(self) -> None:
        draft, self.current = self.current, None
        self.in_criteria = False
        self.in_story = False
        self.item = None
        if draft is None or not draft.keep:
            return
        self.requirements.append(
            Requirement(
                number=draft.number,
                title=draft.title,
                user_story=_join(draft.story_parts) or None,
                criteria=tuple(
                    Criterion(number=item.number, text=_join(item.parts), location=Location(file=self.file, line=item.line))
                    for item in draft.criteria
                ),
                location=Location(file=self.file, line=draft.line),
            )
        )

    def _error(self, line: int, message: str) -> None:
        self.errors.append(ScanError(kind=ErrorKind.SPEC_SYNTAX, message=message, location=Location(file=self.file, line=line)))


def _closes_fence(line: str, fence: str) -> bool:
    closing = re.fullmatch(r" {0,3}(`+|~+)[ \t]*", line)
    return closing is not None and closing.group(1)[0] == fence[0] and len(closing.group(1)) >= len(fence)


def _join(parts: list[str]) -> str:
    return " ".join(part for part in parts if part)

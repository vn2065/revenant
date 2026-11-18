"""Build the static graveyard page from a Report (spec-graveyard Requirements 8.2, 8.3, 12.1 and 12.3).

The page is one self-contained HTML document. Its data is one compact JSON object in a script
element. Characters that could end the element early, or that some parsers treat as line breaks,
are written as escapes, so that no finding subject can change the page's structure. The assets
are read with `importlib.resources`, so the installed package carries them. The static object
holds no token, no timestamp and no absolute path.
"""

import json
import re
from importlib import resources

from revenant.models import Report
from revenant.report.wording import describe_difference
from revenant.runtime import implements

PLACEHOLDER = re.compile(r"__REVENANT_(DATA|CSS|JS)__")
ESCAPES = {
    "<": "\\u003c",
    ">": "\\u003e",
    "&": "\\u0026",
    "\u2028": "\\u2028",
    "\u2029": "\\u2029",
}


@implements("spec-graveyard/REQ-8.2", "spec-graveyard/REQ-8.3", "spec-graveyard/REQ-12.1", "spec-graveyard/REQ-12.3")
def render_static_page(report: Report) -> str:
    """Return the static HTML page for `report`. The same report always gives the same text."""
    return _page({"live": False, "messages": report_messages(report), "report": report.model_dump(mode="json")})


@implements("spec-graveyard/REQ-9.2", "spec-graveyard/REQ-10.2", "spec-graveyard/REQ-11.1")
def render_live_page(report: Report, token: str, content_version: str) -> str:
    """Return the live page for `report`. It carries the token and the content version of the scan it shows."""
    return _page(
        {
            "live": True,
            "messages": report_messages(report),
            "report": report.model_dump(mode="json"),
            "token": token,
            "version": content_version,
        }
    )


def _page(payload: dict[str, object]) -> str:
    values = {"DATA": _script_json(payload), "CSS": _asset("graveyard.css"), "JS": _asset("graveyard.js")}
    return PLACEHOLDER.sub(lambda match: values[match.group(1)], _asset("graveyard.html"))


def report_messages(report: Report) -> dict[str, list[str]]:
    """Return, for each finding ID, the sentences for its differences, as the Markdown report writes them (Requirement 5.2)."""
    return {finding.id: [describe_difference(difference) for difference in finding.differences] for finding in report.findings}


def _script_json(data: object) -> str:
    """Return compact JSON with the characters that are unsafe inside a script element escaped."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return "".join(ESCAPES.get(character, character) for character in text)


def _asset(name: str) -> str:
    return (resources.files("revenant.graveyard") / "assets" / name).read_text(encoding="utf-8")

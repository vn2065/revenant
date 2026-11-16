"""Render a report as JSON for machines (Requirements 14.1, 14.2, 15.4 and 18.4).

The output is the report model's own data, in the model's field order, so the schema version,
the status counts, the UNTRACED list, every finding and every error appear as the models
define them. Each difference also gets a `message` field right after its `kind`, holding the
plain-language sentence from `report/wording.py`. The renderer adds the sentence rather than the
model, so `models.py` does not import the wording module.

The text is UTF-8 with two-space indentation and `\\n` line endings, and it never contains a
timestamp, an absolute path or a random value, so the same content always gives the same text.
"""

import json

from revenant.models import Difference, Report
from revenant.report.wording import describe_difference
from revenant.runtime import implements


@implements("drift-detector-core/REQ-14.1", "drift-detector-core/REQ-14.2", "drift-detector-core/REQ-18.4")
def render_json(report: Report) -> str:
    """Return the JSON report for `report`, ending with a newline."""
    data = report.model_dump(mode="json")
    for finding_data, finding in zip(data["findings"], report.findings):
        finding_data["differences"] = [
            _with_message(difference_data, difference) for difference_data, difference in zip(finding_data["differences"], finding.differences)
        ]
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def _with_message(difference_data: dict[str, object], difference: Difference) -> dict[str, object]:
    """Return the difference's fields with its sentence placed right after its kind (18.4)."""
    rest = {key: value for key, value in difference_data.items() if key != "kind"}
    return {"kind": difference_data["kind"], "message": describe_difference(difference), **rest}

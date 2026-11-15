"""Plain-language sentences for differences (Requirements 18.1, 18.2 and 18.5).

Every difference kind has one sentence. Names of functions, parameters and fields go in
backticks. Values are plain text, a missing value is `none`, and a declared value and a code
value are joined with an arrow. A field's status becomes `Became optional` or `Became required`
according to the code side. A return annotation's difference has the subject `return`, so its
sentence names no function. The sentence depends only on the difference, so the Markdown
report and the JSON report always say the same thing about the same difference.
"""

from revenant.models import Difference, DifferenceKind
from revenant.runtime import implements

ARROW = " → "
PARAMETER_KIND_WORDS = {
    "positional_only": "positional-only",
    "positional_or_keyword": "positional or keyword",
    "var_positional": "*args",
    "keyword_only": "keyword-only",
    "var_keyword": "**kwargs",
}


@implements("drift-detector-core/REQ-18.1", "drift-detector-core/REQ-18.2", "drift-detector-core/REQ-18.5")
def describe_difference(difference: Difference) -> str:
    """Return the one-line, plain-language sentence for a difference."""
    kind, subject = difference.kind, difference.subject
    spec, code = difference.spec_value, difference.code_value
    if kind is DifferenceKind.NAME:
        return f"Name changed: `{spec}`{ARROW}`{code}`"
    if kind is DifferenceKind.PARAMETER_MISSING_IN_CODE:
        return f"Parameter missing in code: `{subject}`"
    if kind is DifferenceKind.PARAMETER_EXTRA_IN_CODE:
        return f"Parameter added in code: `{subject}`"
    if kind is DifferenceKind.PARAMETER_NAME:
        return f"Parameter renamed: `{spec}`{ARROW}`{code}`"
    if kind is DifferenceKind.PARAMETER_KIND:
        return f"Parameter kind changed: `{subject}` {_kind_words(spec)}{ARROW}{_kind_words(code)}"
    if kind in (DifferenceKind.PARAMETER_OPTIONALITY, DifferenceKind.PARAMETER_DEFAULT):
        return f"Default changed: `{subject}` {_shown(spec)}{ARROW}{_shown(code)}"
    if kind is DifferenceKind.PARAMETER_ANNOTATION:
        return f"Parameter type changed: `{subject}` {_shown(spec)}{ARROW}{_shown(code)}"
    if kind is DifferenceKind.RETURN_ANNOTATION:
        return f"Return type changed: {_shown(spec)}{ARROW}{_shown(code)}"
    if kind is DifferenceKind.FIELD_MISSING_IN_CODE:
        return f"Field missing in code: `{subject}`"
    if kind is DifferenceKind.FIELD_EXTRA_IN_CODE:
        return f"Field added in code: `{subject}`"
    if kind is DifferenceKind.FIELD_OPTIONALITY:
        verb = "Became optional" if code == "optional" else "Became required"
        return f"{verb}: `{subject}`"
    if kind is DifferenceKind.FIELD_ANNOTATION:
        return f"Field type changed: `{subject}` {_shown(spec)}{ARROW}{_shown(code)}"
    if kind is DifferenceKind.FIELD_DEFAULT:
        return f"Default changed: `{subject}` {_shown(spec)}{ARROW}{_shown(code)}"
    if kind is DifferenceKind.FIELD_DEFAULT_FACTORY:
        return f"Default factory changed: `{subject}` {_shown(spec)}{ARROW}{_shown(code)}"
    raise ValueError(f"no wording for difference kind {kind!r}")


def _shown(value: str | None) -> str:
    return "none" if value is None else value


def _kind_words(value: str | None) -> str:
    return PARAMETER_KIND_WORDS.get(_shown(value), _shown(value))

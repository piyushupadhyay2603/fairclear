"""Deterministic detectors.

Each detector takes the promotion text and returns evidence (a short quote) when
the rule looks breached, or None when it doesn't.
"""

import re
from collections.abc import Callable

Detector = Callable[[str], str | None]

_DETECTORS: dict[str, Detector] = {}


def detector(name: str) -> Callable[[Detector], Detector]:
    def register(fn: Detector) -> Detector:
        _DETECTORS[name] = fn
        return fn

    return register


def get_detector(name: str) -> Detector:
    try:
        detect = _DETECTORS[name]
    except KeyError:
        raise KeyError(f"Unknown detector: {name!r}") from None
    return lambda text: detect(normalise(text))


# One-to-one replacements, so match positions stay the same as in the original text.
_LOOKALIKES = str.maketrans(
    {
        "\u2018": "'",  # left single quote
        "\u2019": "'",  # right single quote / curly apostrophe
        "\u201c": '"',
        "\u201d": '"',
        "\u2010": "-",  # hyphen
        "\u2011": "-",  # non-breaking hyphen
        "\u2013": "-",  # en dash
        "\u2014": "-",  # em dash
        "\u00a0": " ",  # non-breaking space
    }
)


def normalise(text: str) -> str:
    """Replace curly quotes, unicode dashes and non-breaking spaces with plain ones."""
    return text.translate(_LOOKALIKES)


def _find(pattern: str, text: str) -> re.Match[str] | None:
    return re.search(pattern, text, flags=re.IGNORECASE)


def _quote(text: str, match: re.Match[str], context: int = 30) -> str:
    """The matched words plus some context, cut at word boundaries, on one line."""
    start = max(match.start() - context, 0)
    end = min(match.end() + context, len(text))
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    quote = " ".join(text[start:end].split())
    prefix = "…" if text[:start].strip() else ""
    suffix = "…" if text[end:].strip() else ""
    return f"{prefix}{quote}{suffix}"


_PERCENT = r"\d+(?:\.\d+)?\s*(?:%|per\s?cent\b)"
_COST_OF_CREDIT = (
    # a figure followed closely by a cost-of-credit word: "9.9% APR", "9.9% fixed"
    rf"{_PERCENT}[^.\n]{{0,15}}?\b(?:apr|p\.?a\.?|interest|rates?|fixed|variable)(?!\w)"
    # a cost-of-credit word followed by a figure: "Rates from 9.9%", "Loans from 9.9 per cent"
    rf"|\b(?:apr|interest|rates?|borrow(?:ing)?|loans?|credit)\b[^.\n]{{0,30}}?{_PERCENT}"
    # a bare 0% offer: "0% for 12 months", "0% on balance transfers". This also catches
    # "0% arrangement fee" on purpose: fees are part of the cost of credit.
    r"|(?<![\d.])0\s*%"
)
# CONC 3.5.5R(5)(b): the example must be labelled with the words "representative example".
# ("29.9% APR representative" labels the APR under CONC 3.5.9R(3), not the example.)
_REPRESENTATIVE = r"\brepresentative example\b"
# Parts of a representative example. These are a heuristic, not the rule's own list.
_EXAMPLE_PARTS = (
    r"\d+(?:\.\d+)?\s*%\s*apr\b|\bapr\b[^.\n]{0,10}?\d+(?:\.\d+)?\s*%",
    r"\btotal (?:amount )?(?:payable|repayable|to repay|cost of credit)\b",
    r"£\s?\d",
    r"\b\d+\s*(?:months?|years?|weeks?)\b",
    r"\b(?:monthly|weekly) (?:re)?payments?\b|\b\d+\s+(?:monthly|weekly) (?:re)?payments?\b",
    r"\b(?:fixed|variable)\b",
)
_MIN_EXAMPLE_PARTS = 3


def _has_representative_example(text: str) -> bool:
    if not _find(_REPRESENTATIVE, text):
        return False
    parts = sum(1 for pattern in _EXAMPLE_PARTS if _find(pattern, text))
    return parts >= _MIN_EXAMPLE_PARTS


def _is_zero(figure: str) -> bool:
    numbers = re.findall(r"\d+(?:\.\d+)?", figure)
    return bool(numbers) and all(float(n) == 0 for n in numbers)


def _cost_of_credit_matches(text: str, *, zero: bool) -> re.Match[str] | None:
    for match in re.finditer(_COST_OF_CREDIT, text, flags=re.IGNORECASE):
        if _is_zero(match.group()) == zero:
            return match
    return None


@detector("rate-without-representative-example")
def rate_without_representative_example(text: str) -> str | None:
    match = _cost_of_credit_matches(text, zero=False)
    if match and not _has_representative_example(text):
        return _quote(text, match)
    return None


@detector("zero-rate-without-representative-example")
def zero_rate_without_representative_example(text: str) -> str | None:
    # A 0% offer only escapes the requirement if all the credit is at 0% APR
    # (CONC 3.5.3R(2A)), which the text alone can't tell us, so this is a warning.
    if _cost_of_credit_matches(text, zero=False):
        return None  # the breach-level rule already covers this promotion
    match = _cost_of_credit_matches(text, zero=True)
    if match and not _has_representative_example(text):
        return _quote(text, match)
    return None

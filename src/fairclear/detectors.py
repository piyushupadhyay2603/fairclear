"""Deterministic detectors.

Each detector takes the promotion text and returns evidence (a short quote) when
the rule looks breached, or None when it doesn't.
"""

import re
from bisect import bisect_left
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


# Look-alike characters replaced with plain ones.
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
        # Invisible characters that split words: soft hyphen, zero-width spaces and joiners.
        "\u00ad": None,
        "\u200b": None,
        "\u200c": None,
        "\u200d": None,
        "\u2060": None,
        "\ufeff": None,
        # Control characters, as from a PDF or a bad paste. Those Python counts as
        # whitespace (tab, line breaks, form feed, 0x1C-0x1F) stay and become spaces below.
        **{chr(c): None for c in [*range(0x00, 0x09), *range(0x0E, 0x1C), 0x7F]},
    }
)


def normalise(text: str) -> str:
    """Make text uniform before matching.

    Replaces curly quotes, unicode dashes and non-breaking spaces with plain ones,
    removes invisible characters and collapses runs of spaces. Line breaks are kept,
    because headings, bullets and paragraphs are real boundaries, except where a line
    break only wraps a sentence, so a phrase wrapped across lines still matches:
    - the line ends in a letter, comma, semicolon or apostrophe and the next line
      starts with a letter, or the next line starts in lowercase; or
    - in all-caps copy, both lines have no lowercase letters and the first ends in a
      capital letter, comma, semicolon or apostrophe (a line ending in a figure, "%"
      or ")" is left as it is). Evidence is quoted
    from the normalised text.
    """
    text = text.translate(_LOOKALIKES).replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[^\S\n]+", " ", text)  # runs of spaces and tabs
    text = re.sub(r" ?\n ?", "\n", text)
    text = re.sub(r"(?<=[a-z,;'])\n(?=[A-Za-z])|\n(?=[a-z])", " ", text)  # soft wrap
    # The same in all-caps copy, but only when both lines are in capitals, so a line
    # ending in "APR" isn't joined to an ordinary line below it.
    text = re.sub(r"(?<=[A-Z,;'])\n(?=[A-Z]{2}|[A-Z]\b)", lambda m: _caps_wrap(text, m), text)
    return text.strip()


def _caps_wrap(text: str, match: re.Match[str]) -> str:
    previous = text[text.rfind("\n", 0, match.start()) + 1 : match.start()]
    following = text[match.end() :].split("\n", 1)[0]
    if re.search(r"[a-z]", previous) or re.search(r"[a-z]", following):
        return "\n"
    return " "


def _find(pattern: str, text: str) -> re.Match[str] | None:
    return re.search(pattern, text, flags=re.IGNORECASE)


_SENTENCE_END = ".!?"


class Evidence(str):
    """A finding's quote, with some context, that also knows the exact words matched."""

    matched: str
    start: int  # where the match starts in the normalised text

    def __new__(cls, quote: str, matched: str, start: int) -> "Evidence":
        evidence = super().__new__(cls, quote)
        evidence.matched = matched
        evidence.start = start
        return evidence


def _quote(text: str, match: re.Match[str], context: int = 30) -> Evidence:
    """The matched words plus some context, cut at word boundaries, on one line."""
    start = max(match.start() - context, 0)
    end = min(match.end() + context, len(text))
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    quote = " ".join(text[start:end].split())
    before, after = text[:start].strip(), text[end:].strip()
    # Keep a space between "…" and a whole sentence, so "Bitcoin." doesn't become "Bitcoin.…".
    prefix = ("… " if before[-1] in _SENTENCE_END else "…") if before else ""
    suffix = (" …" if quote[-1] in _SENTENCE_END else "…") if after else ""
    return Evidence(f"{prefix}{quote}{suffix}", " ".join(match.group().split()), match.start())


# (?<!\d): a figure starts at its first digit. Without it, a long run of digits is
# retried from every digit, which takes time that grows with the square of its length.
_PERCENT = r"(?<!\d)\d+(?:\.\d+)?\s*(?:%|per\s?cent\b)"
# "rate" as a verb: "customers rate us", "would rate the app 5 stars".
_NOT_VERB_RATE = r"(?!\s+(?:us|our|it|them|the|this|that|their|my|your|its|a|an|him|her)\b)"
_COST_OF_CREDIT = (
    # a figure followed closely by a cost-of-credit word: "9.9% APR", "9.9% fixed"
    rf"{_PERCENT}[^.!?\n]{{0,15}}?\b(?:apr|p\.?a\.?|interest|fixed|variable"
    # "rate" but not the verb: "95% of customers rate us"
    rf"|rates?{_NOT_VERB_RATE})(?!\w)"
    # a cost-of-credit word followed by a figure: "Rates from 9.9%", "Loans from 9.9 per cent"
    rf"|\b(?:apr|interest|rates?{_NOT_VERB_RATE}|borrow(?:ing)?|loans?|credit)\b"
    rf"[^.!?\n]{{0,30}}?{_PERCENT}"
    # a bare 0% offer: "0% for 12 months", "0% on balance transfers". This also catches
    # "0% arrangement fee" on purpose: fees are part of the cost of credit.
    r"|(?<![\d.])0\s*%|\bzero\s*(?:%|per\s?cent\b)"
)
# Savings and deposit interest is not the cost of credit: "earn 4.5% interest on your
# savings". A figure labelled APR, or a sentence that is also about borrowing ("borrow
# against your savings at 6%"), is still credit.
_NOT_CREDIT_RATE = r"\b(?:savings?|savers?|isas?|aer|earn(?:s|ing)?|deposit accounts?)\b"
# Money amounts that relate to the cost of credit (CONC 3.5.5R): repayments
# ("£89 a month", "from £25 a week", "monthly repayments of £92.18") and fees
# ("arrangement fee £195"). The amount borrowed ("borrow £3,000") is not one.
_PER_PERIOD = (
    r"(?:a|per|each|every)\s+(?:month|week|day|fortnight)|pcm|p/?m|p/?w|/\s?(?:month|mo|week|wk)"
)
_COST_AMOUNT = (
    rf"£\s?\d[\d,]*(?:\.\d+)?\s*(?:{_PER_PERIOD})\b"
    r"|\b(?:monthly|weekly)\s+(?:re)?payments?\s+(?:of\s+|from\s+)?(?:just\s+|only\s+)?£\s?\d"
    r"|\b(?:re)?payments?\s+of\s+(?:just\s+|only\s+)?£\s?\d"
    r"|\b(?:arrangement|admin(?:istration)?|broker|set[- ]up|application|late payment"
    r"|annual|account)\s+fees?\b[^.!?\n]{0,15}?£\s?\d"
    r"|£\s?\d[\d,]*(?:\.\d+)?\s+(?:arrangement|admin(?:istration)?|broker|set[- ]up"
    r"|application|annual)\s+fees?\b"
)
# Repayments people earn or save are not a cost: "save £50 a month", "earn £10 a week".
_NOT_A_COST = (
    r"\b(?:save|saves|saving|earn|earns|spend|spends|cashback|rewards?|win|pocket|salary"
    r"|income|rent|bills?|premiums?|insurance|cover|subscriptions?|membership|plan)\b"
    r"[^.!?\n]{0,30}\Z"
)


# Wording that shows a price is paid on credit even without the word "finance".
_FINANCE_CUE = (
    r"\b(?:drive away|no deposit|deposit (?:of|from|required|needed)|spread the cost"
    r"|brokers?|arrangement fees?|(?:re)?payments?)\b"
)


def _cost_amount(text: str) -> re.Match[str] | None:
    # Found once and reused, so copy with many amounts stays fast: the sentences, where
    # each ends, and whether the copy around a sentence is about credit.
    sentences: list[re.Match[str]] = []
    ends: list[int] = []
    about_credit: dict[int, bool] = {}
    for match in re.finditer(_COST_AMOUNT, text, flags=re.IGNORECASE):
        if _is_zero(match.group()):
            continue
        if _find(_NOT_A_COST, text[max(match.start() - 40, 0) : match.start()]):
            continue
        # Only a cost of credit when the copy around it is about credit: "car finance from
        # £149 a month", not "insurance from £12 a month" or "rent from £800 pcm".
        if not sentences:
            sentences = list(re.finditer(_SENTENCE, text))
            ends = [m.end() for m in sentences]
        index = bisect_left(ends, match.end())  # the first sentence ending at or after it
        if index not in about_credit:
            nearby = " ".join(m.group() for m in sentences[max(index - 1, 0) : index + 2])
            about_credit[index] = bool(_find(f"{_STRONG_CREDIT_WORD}|{_FINANCE_CUE}", nearby))
        if not about_credit[index]:
            continue
        return match
    return None


# CONC 3.5.5R(5)(b): the example must be labelled with the words "representative example".
# ("29.9% APR representative" labels the APR under CONC 3.5.9R(3), not the example.)
_REPRESENTATIVE = r"\brepresentative example\b"
# Parts of a representative example. These are a heuristic, not the rule's own list.
_EXAMPLE_PARTS = (
    r"(?<!\d)\d+(?:\.\d+)?\s*%\s*apr\b|\bapr\b[^.\n]{0,10}?\d+(?:\.\d+)?\s*%",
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
    if re.search(r"\bzero\b", figure, flags=re.IGNORECASE):
        return True
    numbers = re.findall(r"\d+(?:\.\d+)?", figure)
    return bool(numbers) and all(float(n) == 0 for n in numbers)


def _cost_of_credit_matches(text: str, *, zero: bool) -> re.Match[str] | None:
    for match in re.finditer(_COST_OF_CREDIT, text, flags=re.IGNORECASE):
        if _is_zero(match.group()) != zero:
            continue
        sentence = _sentence_around(text, match)
        if (
            not _find(r"\bapr\b", match.group())
            and _find(_NOT_CREDIT_RATE, sentence)
            and not _find(_STRONG_CREDIT_WORD, sentence)
        ):
            continue  # savings interest, unless the sentence is also about borrowing
        return match
    return None


def _sentence_around(text: str, match: re.Match[str]) -> str:
    start = max(text.rfind(c, 0, match.start()) for c in ".!?\n") + 1
    ends = [i for i in (text.find(c, match.end()) for c in ".!?\n") if i != -1]
    return text[start : min(ends) if ends else len(text)]


@detector("rate-without-representative-example")
def rate_without_representative_example(text: str) -> str | None:
    match = _cost_of_credit_matches(text, zero=False)
    if not match and not _zero_rate_context(text):
        match = _cost_amount(text)  # a 0% offer's repayments are left to the 0% rule
    if match and not _has_representative_example(text):
        return _quote(text, match)
    return None


def _zero_rate_context(text: str) -> bool:
    return bool(_cost_of_credit_matches(text, zero=True) or _find(_INTEREST_FREE, text))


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


# An APR figure: "29.9% APR", "APR 29.9%", "19.9% variable APR", "29.9 per cent APR",
# "APR (variable) 19.9%", "APR - 29.9%".
_APR = r"(?:apr|a\.p\.r\.?)(?!\w)"
_APR_WORD = r"(?:fixed|variable|typical|representative|rep\.?|\(\w+\))"
_APR_FIGURE = (
    rf"{_PERCENT}\s*(?:{_APR_WORD}\s*){{0,2}}{_APR}"
    rf"|\b{_APR}(?:\s*(?:{_APR_WORD}|of|is|from|just|only|up to|at|[:\-–]))*\s*{_PERCENT}"
)
# The label: "representative" or "rep", but not "representative example", which labels
# the example rather than the APR.
_APR_LABEL = r"\brepresentative\b(?!\s*example)"
# "Rep" only counts right next to the figure: "Rep. APR 12.9%", "29.9% APR rep".
_REP_BEFORE = r"\brep\.?\s*\Z"
_REP_AFTER = r"\A\s*\(?rep\b(?!\.?\s*example)"
_CLAUSE_END = r"[.!?](?:\s|$)"


def _apr_is_labelled(text: str, match: re.Match[str]) -> bool:
    # The label can sit on the line above or below, as it often does in ads, but not
    # in another sentence.
    raw_before = text[max(match.start() - 30, 0) : match.start()]
    raw_after = text[match.end() : match.end() + 30]
    if _find(_REP_BEFORE, raw_before) or _find(_REP_AFTER, raw_after):
        return True
    before = re.split(_CLAUSE_END, raw_before)[-1]
    after = re.split(_CLAUSE_END, raw_after)[0]
    return bool(_find(_APR_LABEL, f"{before} {match.group()} {after}"))


# CONC 3.5.9R(3): a representative APR must be labelled with the word "representative"
# ("29.9% APR representative", "Representative 29.9% APR"). Not needed when the APR
# shown applies to every agreement made from the promotion, which the text alone can't
# tell us, so this is a warning.
@detector("apr-not-labelled-representative")
def apr_not_labelled_representative(text: str) -> str | None:
    for match in re.finditer(_APR_FIGURE, text, flags=re.IGNORECASE):
        if not _apr_is_labelled(text, match):
            return _quote(text, match)
    return None


# CONC 3.5.7R(1): a promotion must show a representative APR, even with no rate in it, if
# it targets people whose access to credit may be restricted, offers an incentive to
# take credit, or makes a favourable comparison about credit. CONC 3.5.8G(5) lists
# special offers among incentives; we treat a payment holiday as one. Exceptions in
# 3.5.7R(3): 0% APR credit (handled below), and overdrafts from some firms and
# community finance lenders (not detectable from the text).
_ACCEPTED = (
    r"[^.!?\n]{0,30}\b(?:welcome|considered|accepted|ok(?:ay)?|no problem|not a problem"
    r"|(?:we )?can (?:still )?help)\b"
)
_CREDIT_PROBLEM = (
    r"(?:ccjs?|county court judge?ments?|defaults|arrears|missed payments|ivas?"
    r"|bankruptcy|debt management plans?)"
)
_RESTRICTED_ACCESS = (
    r"\b(?:bad|poor|adverse|impaired|damaged)\s+credit\b"
    # ("No credit checks" claims are handled by guaranteed-credit, which knows about
    # soft searches.)
    r"|\b(?:low|no|limited|thin|short)\s+credit\s+(?:history|score|rating|record|file)\b"
    r"|\bshort on credit history\b|\bcredit (?:issues|problems)\b"
    r"|\bstruggling with (?:your )?credit\b|\brebuild (?:your )?credit\b|\bcredit[- ]builder\b"
    r"|\bfirst[- ]time borrowers?\b"
    r"|\b(?:been |were |was )?(?:refused|declined|turned down)\s+"
    r"(?:elsewhere|before|by (?:your|other))"
    r"|\bbeen (?:refused|declined|turned down)\b"
    rf"|\b{_CREDIT_PROBLEM}(?:\s*(?:,|and|or|&)\s*{_CREDIT_PROBLEM}){{0,4}}(?={_ACCEPTED})"
    rf"|\b(?:for|with) (?:people |those |customers )?(?:with |who have )?{_CREDIT_PROBLEM}\b"
)
_MONEY_AMOUNT = r"(?:£|\$|€)\s?\d[\d,]*(?:\.\d+)?"
_INCENTIVE = (
    r"\bfree\s+(?:gift|voucher|gift card|iphone|ipad|laptop|tv|holiday|prize)s?\b"
    r"|\bcash\s?back\b"
    rf"|{_MONEY_AMOUNT}\s+(?:[A-Z]\w+\s+)?(?:cash|off|reward|bonus|voucher|gift card|credit)\b"
    rf"|\b(?:welcome|sign[- ]up|joining) bonus\b|\bbonus of {_MONEY_AMOUNT}"
    rf"|\bget {_MONEY_AMOUNT} back\b"
    r"|\b(?:refer|introduce|invite)\s+(?:a\s+|your\s+)?friends?\b"
    rf"|\b(?:get|earn|receive|claim)\s+(?:an?\s+extra\s+)?{_MONEY_AMOUNT}\b[^.!?\n]{{0,40}}?"
    r"\b(?:when|if|once)\s+(?:you|they|your)\b"
    rf"|\bwin\b[^.!?\n]{{0,20}}?(?:{_MONEY_AMOUNT}|holiday|prize|iphone|ipad|car)\b"
)
# Deferred payment is itself a credit offer, so it counts in any sentence.
_DEFERRAL = (
    r"\bpayment holiday\b|\bno (?:payments?|repayments?) (?:for|until)\b"
    r"|\b(?:buy|pay) nothing (?:for|until)\b"
)
_COMPARISON = (
    r"\b(?:cheaper|lower|better) than (?:(?:the|other|most|many|your|big|leading|typical)\s+){0,2}"
    r"(?:high[- ]street|banks?|lenders?|competitors?|rivals?|providers?|average|current|existing"
    r"|elsewhere|others)\b"
    r"|\b(?:lower|better|cheaper) (?:rates?|aprs?|deals?|repayments?) than\b"
    r"|\b(?:lowest|cheapest|best|most competitive)\s+(?:rates?|deals?|loans?|aprs?)\b"
    rf"|\bsave (?:up to |over )?(?:{_MONEY_AMOUNT}|\d+%)[^.!?\n]{{0,25}}?\b(?:on (?:your )?"
    r"(?:loan|credit|interest|repayments|borrowing|card)|by (?:switching|consolidating|moving)"
    r"|when you (?:switch|consolidate|transfer)|(?:a|per) (?:year|month))"
)
# Incentives and comparisons only count when the same sentence is about credit.
_CREDIT_WORD = (
    r"\b(?:loans?|credit|finance|borrow\w*|lend\w*|cards?|mortgages?|overdrafts?|apr"
    r"|instalments?|pay (?:later|monthly)|repayments?|balance transfers?|rates?|interest)\b"
)
_TYPICAL_APR = r"\btypical\b"
# CONC 3.5.7R(3)(b): the rule doesn't apply to credit at 0% APR. Only explicit wording
# counts ("interest-free credit", "0% interest finance"): "interest-free for 12 months"
# is a promotional period, and "no interest" is too loose to show a 0% APR.
_INTEREST_FREE = (
    r"\b(?:interest[- ]free|0\s*%\s*interest)\s+"
    r"(?:credit|finance|loans?|instalments?|payments?|payment plans?|repayment plans?)\b"
)


@detector("apr-required-without-rate")
def apr_required_without_rate(text: str) -> str | None:
    # A "typical" APR is not a representative APR.
    for match in re.finditer(_APR_FIGURE, text, flags=re.IGNORECASE):
        if not _find(_TYPICAL_APR, text[max(match.start() - 15, 0) : match.end()]):
            return None
    if _find(_INTEREST_FREE, text) and not _cost_of_credit_matches(text, zero=False):
        return None
    match = _first_unnegated(f"{_RESTRICTED_ACCESS}|{_DEFERRAL}", text)
    if match:
        return _quote(text, match)
    # A heading or neighbouring sentence can supply the credit context:
    # "WELCOME BONUS\nOpen a credit card today."
    sentences = list(re.finditer(_SENTENCE, text))
    for i, sentence in enumerate(sentences):
        nearby = " ".join(s.group() for s in sentences[max(i - 1, 0) : i + 2])
        if not _find(_CREDIT_WORD, nearby):
            continue
        match = _first_unnegated(
            f"{_INCENTIVE}|{_COMPARISON}", text, sentence.start(), sentence.end()
        )
        if match:
            return _quote(text, match)
    return None


# CONC 3.5.9R(1): an APR must be shown as "%APR", as in "29.9% APR". Flags the forms
# that put the word first ("APR 29.9%", "APR: 29.9%") or spell out the percentage
# ("29.9 per cent APR", "29.9 per cent variable APR"). A "%" figure with words before
# "APR" ("19.9% variable APR") is allowed. This is a warning.
_SPACE = r"[ \t]"
_APR_WORD_FIRST = (
    rf"\b{_APR}(?:{_SPACE}*(?:{_APR_WORD}|of|is|from|just|only|up to|at|[:\-–,]))*{_SPACE}*"
    rf"\d+(?:\.\d+)?{_SPACE}*(?:%|per{_SPACE}?cent\b)"
)
_SPELLED_PERCENT_APR = rf"\b\d+(?:\.\d+)?\s*per\s?cent\s*(?:{_APR_WORD}\s*){{0,2}}{_APR}"
# "29.9% APR" just before the match means its "APR" belongs to that figure, as in
# "29.9% APR 10% deposit".
_FIGURE_BEFORE_APR = rf"{_PERCENT}\s*(?:{_APR_WORD}\s*){{0,2}}\Z"


@detector("apr-not-shown-as-percent-apr")
def apr_not_shown_as_percent_apr(text: str) -> str | None:
    pattern = f"{_APR_WORD_FIRST}|{_SPELLED_PERCENT_APR}"
    for match in re.finditer(pattern, text, flags=re.IGNORECASE):
        if not _find(_FIGURE_BEFORE_APR, text[max(match.start() - 30, 0) : match.start()]):
            return _quote(text, match)
    return None


# CONC 3.5.9R(2): an APR that can change must carry the word "variable". The text alone
# can't prove the rate can change, so this only fires (as a warning) when the promotion
# itself says the rate is variable or may change, and an APR figure lacks the word.
_RATE_WORD = r"(?:rates?|aprs?|interest(?: rates?)?)"
_RATE_IS_VARIABLE = (
    r"\bvariable[\s-]+(?:rates?|interest|aprs?)\b"
    rf"|\b{_RATE_WORD}\s+(?:is|are)\s+variable\b|\b{_RATE_WORD}\s*:\s*variable\b"
    r"|\b(?:tracks?|tracker|linked to)\b[^.!?\n]{0,30}?\bbase rate\b"
)
# "Vary" is left out: "the rate you're offered may vary" is about the rate a customer
# gets, not a rate that changes later.
_RATE_MAY_CHANGE = (
    rf"\b{_RATE_WORD}\b[^.!?\n]{{0,30}}?\b(?:may|can|could|might|will)\s+"
    r"(?:change|go up|rise|increase)\b"
    rf"|\b{_RATE_WORD}\b[^.!?\n]{{0,30}}?\b(?:is|are)\s+subject to change\b"
)
# The rate a customer is offered depends on them: "the rate you are offered may change
# depending on your credit score" is not a changeable rate.
_PERSONAL_RATE = (
    r"\byou(?:'re| are)?\s+offered\b|\boffered to you\b|\boffer you\b"
    r"|\bdepend(?:s|ing)? on your\b|\byour (?:personal )?circumstances\b"
    r"|\bcredit (?:score|history|rating|record)\b"
)
_VARIABLE_LABEL = r"\bvariable\b"
# A label on the line just below, as ads often set it out: "29.9% APR\nVariable rate".
_VARIABLE_NEXT_LINE = (
    r"\A[^.!?\n]*[.!?]?[ \t]*\n[ \t]*\(?variable"
    r"(?:\s+(?:rate|interest|apr)\b|[ \t]*\)?[ \t]*[.!]?[ \t]*(?:\n|\Z))"
)
# A standalone label just before: "Variable rate. Representative 19.9% APR". It must
# start its own line or sentence: "Our card has a variable rate. 19.9% APR" is a
# statement, not a label.
_VARIABLE_BEFORE = (
    r"[.!?\n][ \t]*\(?variable(?:\s+(?:rate|interest|apr))?\)?\s*[.:\-–]?\s*"
    r"(?:representative\s*|rep\.?\s*)?\Z"
)


def _rate_can_change(text: str) -> bool:
    for sentence in re.finditer(_SENTENCE, text):
        words = sentence.group()
        if words.rstrip().endswith("?"):
            continue  # a question, not a statement
        if _first_unnegated(_RATE_IS_VARIABLE, text, sentence.start(), sentence.end()):
            return True
        if _find(_PERSONAL_RATE, words):
            continue
        if _first_unnegated(_RATE_MAY_CHANGE, text, sentence.start(), sentence.end()):
            return True
    return False


@detector("apr-not-labelled-variable")
def apr_not_labelled_variable(text: str) -> str | None:
    if not _rate_can_change(text):
        return None
    for match in re.finditer(_APR_FIGURE, text, flags=re.IGNORECASE):
        # Same clause and same line; the lines above and below are checked separately.
        before = re.split(rf"{_CLAUSE_END}|\n", text[max(match.start() - 30, 0) : match.start()])[
            -1
        ]
        after_raw = text[match.end() : match.end() + 40]
        after = re.split(rf"{_CLAUSE_END}|\n", after_raw)[0]
        if _find(_VARIABLE_LABEL, f"{before} {match.group()} {after}"):
            continue
        if re.search(_VARIABLE_NEXT_LINE, after_raw, flags=re.IGNORECASE):
            continue
        window = text[max(match.start() - 40, 0) : match.start()]
        if _find(_VARIABLE_BEFORE, ("\n" if match.start() <= 40 else "") + window):
            continue
        return _quote(text, match)
    return None


# CONC 3.5.8G(4): claims about how fast or easy it is to get a decision or the money can
# be an incentive under CONC 3.5.7R(1)(c), which then needs a representative APR. The
# guidance says this depends on context, so this is a warning.
_NUMBER_WORD = r"(?:one|two|three|four|five|ten|fifteen|twenty|thirty|sixty|a few|a couple of)"
_QUICK_TIME = (
    r"(?:with)?in\s+(?:(?:as little as|as few as|just|only|under|less than)\s+)?"
    r"(?:seconds|minutes|an hour|the hour"
    rf"|(?:\d+|{_NUMBER_WORD})\s*(?:seconds?|minutes?|mins?|hours?))\b"
)
_SPEED_CLAIM = (
    r"\b(?:instant|immediate|same[- ]day|on[- ]the[- ]spot)[- ]+"
    r"(?:decisions?|approvals?|loans?|cash|credit|payouts?|funds|money|lending"
    r"|decisions? in principle)\b"
    # "instant credit score check" is about the score, not the credit
    r"(?!\s+(?:scores?|checks?|reports?|ratings?|files?|history|searches?)\b)"
    r"|\b(?:approved|accepted|decided|paid out)\s+instantly\b"
    r"|\binstantly\s+(?:approved|accepted|decided)\b"
    rf"|\b(?:decisions?|decisions? in principle|approvals?|approved|accepted|decided)\b"
    rf"[^.!?\n]{{0,25}}?\b{_QUICK_TIME}"
    rf"|\b(?:money|cash|funds|payouts?|your loan|the loan)\b[^.!?\n]{{0,25}}?\b{_QUICK_TIME}"
    r"|\b(?:fast|quick|rapid|speedy)\s+(?:cash|loans?|credit|funds|approvals?|decisions?)\b"
    # tools and topics, not speed: "quick loan calculator", "fast credit check"
    r"(?!\s+(?:cards?\s+)?(?:calculators?|comparisons?|compare|checks?|checkers?|scores?"
    r"|tools?|withdrawals?|guides?|sites?|searches?)\b)"
    r"(?![^.!?\n]{0,15}\b(?:about|on|for)\s+(?:your\s+)?(?:savings|isa|insurance|pension)\b)"
    r"|\b(?:money|cash|funds|your loan|the loan|loans?)\b[^.!?\n]{0,25}?"
    r"\b(?:the\s+)?same[- ]day\b"
    r"|\b(?:loans?|credit|finance)\s+(?:(?:is|are|can be|will be)\s+)?"
    rf"(?:pays?|paid|paying)\s+out\b[^.!?\n]{{0,15}}?\b{_QUICK_TIME}"
    r"|\bquick (?:and|&) easy\s+(?:loans?|credit|finance|borrowing)\b"
)
# "Don't expect instant decisions": only the next couple of words are denied, so
# "don't expect delays: loans paid out within minutes" is still a claim.
_DONT_EXPECT = r"\b(?:don'?t|do not|never)\s+expect\s+(?:[\w'-]+\s+){0,2}\Z"
# Neighbouring sentences only supply credit context with a clear credit word, not
# "rates", "interest" or "cards", which also appear in insurance and savings copy.
_STRONG_CREDIT_WORD = (
    r"\b(?:loans?|credit|finance|borrow\w*|lend(?:er|ers|ing)|mortgages?|overdrafts?|apr"
    r"|pay later)\b"
)


@detector("apr-missing-with-speed-claim")
def apr_missing_with_speed_claim(text: str) -> str | None:
    for match in re.finditer(_APR_FIGURE, text, flags=re.IGNORECASE):
        if not _find(_TYPICAL_APR, text[max(match.start() - 15, 0) : match.end()]):
            return None
    if _find(_INTEREST_FREE, text) and not _cost_of_credit_matches(text, zero=False):
        return None
    sentences = list(re.finditer(_SENTENCE, text))
    for i, sentence in enumerate(sentences):
        neighbours = " ".join(s.group() for s in sentences[max(i - 1, 0) : i + 2])
        if not (_find(_CREDIT_WORD, sentence.group()) or _find(_STRONG_CREDIT_WORD, neighbours)):
            continue
        match = _first_unnegated(_SPEED_CLAIM, text, sentence.start(), sentence.end())
        while match and _find(_DONT_EXPECT, text[max(match.start() - 30, 0) : match.start()]):
            match = _first_unnegated(_SPEED_CLAIM, text, match.end(), sentence.end())
        if match:
            return _quote(text, match)
    return None


# CONC 3.3.3R(1): don't say or imply credit is available whatever the customer's
# circumstances. "Bad credit considered" and "subject to status" are fine: they
# don't promise acceptance.
_CREDIT_STANDING = (
    r"(?:credit\s+(?:history|score|rating|record|file|status|situation)"
    r"|credit(?=\s*(?:[,.!?;:\n]|$))|(?:employment\s+|financial\s+)?status)"
)
_GUARANTEED_CREDIT = (
    r"\bguaranteed\s+(?:(?:cash|car|payday|personal|instant|guarantor)\s+)?"
    r"(?:loans?|credit|finance|approval|acceptance|lending|advances?)\b"
    r"|\bguaranteed to (?:be (?:approved|accepted)|get (?:a )?(?:loan|credit|finance))\b"
    r"|\b(?:approval|acceptance|loans?|credit|finance)\s+(?:is\s+)?(?:100%\s+)?guaranteed\b"
    r"|\b100%\s+(?:approval|acceptance)\b"
    r"|\b(?:everyone|everybody|all applicants|anyone)(?:'?s|\s+is|\s+are|\s+gets?|\s+will be)?\s+"
    r"(?:accepted|approved)\b"
    r"|\bwe (?:accept|approve) (?:everyone|everybody|all applicants|anyone)\b"
    r"|\b(?:credit|loans?|finance) for (?:everyone|everybody|anyone)\b"
    r"|\b(?:no one|nobody)\s+(?:is\s+)?(?:refused|turned down|declined)\b"
    # Not "no credit check to see your rate" or "for a quote": that's a soft search.
    r"|\bno credit checks?\b(?![^.!?\n]{0,30}\b(?:quote|eligibility|impact|(?:see|check) your rate"
    r"|hard (?:credit )?check|full (?:credit )?check)\b)"
    r"|\bbad credit\W{0,3}\s*(?:no problem|not a problem|welcome|ok(?:ay)?|accepted|guaranteed)\b"
    # Only credit standing: "whatever your circumstances, we're here to help" is fine.
    rf"|\b(?:regardless of|whatever|no matter)\s+(?:your\s+|what your\s+)?{_CREDIT_STANDING}"
    r"|\b(?:regardless of|no matter)\s+(?:your\s+)?(?:income|employment)\b"
    r"|\b(?:no|never)\s+(?:refusals|turned down|declined)\b"
    r"|\bcan'?t be (?:turned down|refused|declined)\b"
)


@detector("guaranteed-credit")
def guaranteed_credit(text: str) -> str | None:
    match = _first_unnegated(_GUARANTEED_CREDIT, text)
    return _quote(text, match) if match else None


_BENEFIT = (
    r"\b(earn|returns?|grow your (money|savings|wealth)|profits?|gains?)\b"
    r"|\b(?:your|my) (?:money|savings|wealth|pot|investments?|pension) (?:grow|grows|growing)\b"
    r"|\bgrow(?:s|ing)? (?:your|my) (?:money|savings|wealth|pot|investments?|pension)\b"
    # "the fund pays 5%", not "pay 0.45% a year in fees"
    r"|\b(?:pays|paying|yields?|yielding)\s+"
    r"(?:(?:up to|around|over|about|a fixed|a guaranteed|an?)\s+)?"
    r"\d+(?:\.\d+)?\s*%(?!\s+(?:commission|fees?|charges?|to)\b)"
    # "fixed income" is an asset class and "monthly income statements" are paperwork
    r"|\b(?:a regular|regular|passive|an?) income\b(?!\s+(?:statements?|tax|support)\b)"
    r"|\bup to \d+(\.\d+)?\s*%"
)
# Only phrasing that warns of risk. Bare "lose money" is excluded because it also
# appears in claims like "you can't lose money".
_CRYPTO_RISK_WARNING = r"prepared to lose all (?:(?:of )?(?:the|your) )?money"
# Words that play risk down. "involves little risk" is a claim, not a warning.
_MINIMISER = r"(?:no|zero|little|low|minimal|negligible|limited|small|tiny)"
_RISK = (
    r"\b(?:capital|money|investments?|savings|funds)\s+(?:is\s+|are\s+)?at risk\b"
    rf"|\b(?:involves?|carry|carries)\s+(?:(?!{_MINIMISER}\b)\w+\s+)?risks?\b"
    rf"|(?:^|[.!?:]\s*|\b(?!{_MINIMISER}\b)\w+\s+)risks? of (?:loss|losing)\b"
    r"|\bno guarantee(?:s|d)?\b|\bno risk[- ]free\b"
    r"|\b(?:may|could|might|can) (?:go down|fall)\b|\bgo down as well as up\b"
    r"|\b(?:may|could|might|can) (?:not )?get back (?:less|what you|the (?:full )?amount)"
    r"|\b(?:may|could|might|can) lose\b|\bnot guaranteed\b"
    rf"|{_CRYPTO_RISK_WARNING}"
)


@detector("benefit-without-risk")
def benefit_without_risk(text: str) -> str | None:
    match = _find(_BENEFIT, text)
    if match and not _find(_RISK, text):
        return _quote(text, match)
    return None


_NUMBER_PCT = r"(?:\+|(?<!\d))\d+(?:\.\d+)?\s*(?:%|per\s?cent\b)"  # see _PERCENT
# Things whose past growth is investment performance (not fees, staff or customers).
_INVESTMENT_SUBJECT = (
    r"\b(?:funds?|portfolios?|investments?|shares?|stocks?|index|trusts?|isas?|pensions?|sipps?"
    r"|returns?|performance|value|price|nav)\b"
)
_PAST_PERIOD = (
    r"(?:last|past|previous)\s+(?:year|\d+\s+years|12 months|(?:five|ten|three) years)"
    r"|since (?:launch|inception|(?:19|20)\d\d)|in (?:19|20)\d\d|year to date"
)
# Statements about how an investment actually performed in the past.
_PAST_PERFORMANCE = (
    # Verbs that only describe past returns: "our fund returned 9%".
    r"\b(?:returned|returning|gained|delivered|achieved|outperformed"
    r"|(?:has|have) (?:returned|gained|delivered))"
    r"\s+(?:by\s+)?(?:over\s+|nearly\s+|almost\s+|more than\s+)?(?:an? average of\s+)?"
    rf"{_NUMBER_PCT}"
    # General verbs only when an investment is the subject: "the portfolio has grown by 42%".
    rf"|{_INVESTMENT_SUBJECT}[^.!?\n]{{0,30}}?\b(?:grew|rose|made|was up|were up|"
    r"(?:has|have) (?:grown|risen))\s+(?:by\s+)?(?:over\s+|nearly\s+|almost\s+)?"
    rf"{_NUMBER_PCT}"
    # "Up 18% in the last 12 months", "averaged 7% a year since 2015".
    rf"|\bup\s+{_NUMBER_PCT}\s+(?:in|over|since|this|last|year to date|ytd)\b"
    rf"|\baveraged?\s+(?:annual\s+)?(?:returns?\s+(?:of\s+)?)?{_NUMBER_PCT}\s+(?:a year\s+)?"
    r"(?:over|since|in|for)\b"
    # Noun first, tied to a past period: "returns of 12% last year", "growth of 9% in 2025".
    rf"|\b(?:returns?|growth|performance|gains?)\s*(?:of|:)?\s*{_NUMBER_PCT}[^.!?\n]{{0,20}}?"
    rf"\b(?:{_PAST_PERIOD})"
    # A past period, then an investment and a figure: "over the past 5 years, our fund made 7%".
    rf"|\b(?:{_PAST_PERIOD})\b[^.!?\n]{{0,40}}?{_INVESTMENT_SUBJECT}[^.!?\n]{{0,30}}?"
    rf"{_NUMBER_PCT}"
    # Factsheet labels: "5-year performance: +42.3%", "cumulative return 1yr 9.2%".
    r"|\b(?:\d+[- ]?(?:year|yr|month)s?|cumulative|annuali[sz]ed|discrete(?: annual)?)\s+"
    rf"(?:performance|returns?)\b[^.!?\n]{{0,30}}?{_NUMBER_PCT}"
    rf"|{_NUMBER_PCT}\s+(?:annuali[sz]ed|cumulative|average annual)\s+returns?\b"
    rf"|\b(?:19|20)\d\d\s+(?:performance|returns?)\s*:?\s*[+-]?\d+(?:\.\d+)?\s*%"
)
# "Past performance is not (necessarily) a (reliable) guide...", "...does not guarantee...",
# "...should not be seen as an indicator...". The denial has to apply to the guide
# itself: up to four words may sit between them, but no punctuation.
_PAST_PERFORMANCE_WARNING = (
    r"\b(?:past|previous|historic(?:al)?) (?:performance|returns|results)\s+"
    r"(?:(?:is|are|does|do|should|can|may|will|must|would)\s+)?"
    r"(?:not|no|never|isn'?t|aren'?t|doesn'?t|don'?t|cannot|can'?t|shouldn'?t)\s+"
    r"(?:[\w']+\s+){0,4}?"
    r"(?:indicat\w*|guides?|guarantee\w*|predict\w*|reliable|relied|rely|assurance)\b"
)


@detector("past-performance-without-warning")
def past_performance_without_warning(text: str) -> str | None:
    if _find(_PAST_PERFORMANCE_WARNING, text):
        return None
    match = _find(_PAST_PERFORMANCE, text)
    return _quote(text, match) if match else None


_ABSOLUTE_CLAIM = (
    r"\bguaranteed\s+(?:\d+(?:\.\d+)?\s*%\s+)?(?:returns?|profits?|income|growth|gains?)\b"
    r"|\b(?:money|capital|investments?|returns?|savings) (?:is|are) "
    r"(?:100%\s+)?(?:guaranteed|safe)\b"
    r"|\b100%\s+safe\b|\brisk[- ]free\b|\b(?:no|zero) risk\b(?![- ]free)"
    r"|\bcan'?t lose\b|\bcan\s?not lose\b|\b(?:you'?ll|you will|you)\s+never lose\b"
    r"|\brisk nothing\b|\bnothing to lose\b(?!\s+(?:by|but|from|in)\b)"
)
# Words that start a new clause after a comma: "we don't offer advice, and our fund…".
_NEW_CLAUSE = (
    r"(?:[,:]\s*(?:and\s+|so\s+|as\s+)?|\s(?:and|so)\s+)"
    r"(?:we|you|your|our|it|its|this|these|they|their|the|everyone|everybody|anyone|all"
    r"|no one|nobody)\b"
)
_NEGATION_BEFORE = (
    r"(?<!\bwhy )\b(?:not|never|no|isn'?t|aren'?t)\s+(?:an?\s+)?\Z"
    # "no deposit bonus or cashback", "no sign-up bonuses, nor free crypto"
    r"|\bno\s+(?:[\w'-]+,?\s+){1,6}(?:or|nor)\s+(?:an?\s+)?\Z"
    r"|\bno\s+\w+\s+(?:is|are)\s+\Z|\bnothing\s+(?:is\s+)?\Z"
    r"|\bno such thing as\s+(?:an?\s+)?\Z"
    # A denied offer or promise earlier in the same clause: "we don't offer sign-up
    # bonuses, free crypto or cashback", "we can't promise it's risk-free". It ends at
    # a full stop, semicolon, line break, dash, "but", "yet", "however" or a comma that
    # starts a new clause, so "we don't offer advice, but our fund is risk-free" is
    # still a claim. "Never give up" is not a denial.
    r"|\b(?:don'?t|do not|doesn'?t|does not|can'?t|cannot|won'?t|will not|never|no longer)\s+"
    r"(?:offer|give(?!\s+up)|provide|promise|guarantee|pay|run)\b"
    rf"(?:(?!\bbut\b|\byet\b|\bhowever\b|\s-\s|{_NEW_CLAUSE})[^.!?;\n])*\Z"
    # Refusing a kind of customer only covers the next few words: "we never lend to
    # people with bad credit", "we don't accept CCJs", but not "we don't consider your
    # credit score, everyone is approved".
    r"|\b(?:don'?t|do not|doesn'?t|does not|can'?t|cannot|won'?t|will not|never|no longer)\s+"
    r"(?:lend|accept|approve|consider|work with|deal with)\b"
    r"(?:\s+(?!(?:and|or|so|but|everyone|everybody)\b)[\w'-]+){0,4}\s+\Z"
)


def _first_unnegated(
    pattern: str, text: str, start: int = 0, end: int | None = None
) -> re.Match[str] | None:
    """The first match not denied by the words just before it ("not", "no such thing as")."""
    compiled = re.compile(pattern, flags=re.IGNORECASE)
    for match in compiled.finditer(text, start, len(text) if end is None else end):
        before = text[max(match.start() - 60, 0) : match.start()]
        if not _find(_NEGATION_BEFORE, before):
            return match
    return None


@detector("absolute-safety-claim")
def absolute_safety_claim(text: str) -> str | None:
    match = _first_unnegated(_ABSOLUTE_CLAIM, text)
    return _quote(text, match) if match else None


# Coin names and tickers. This rule only runs on copy the user says is crypto, so
# names like Tether and Tron are safe to include. Tickers and names that are common
# English words (SOL, ADA, DOT, LINK, NEAR, UNI, ATOM, Ripple, Avalanche, Polygon)
# are still left out, because a crypto promotion that mentions them in passing,
# such as "connect the dots", would be misread.
_CRYPTO_NAMES = (
    "bitcoin|btc|ethereum|eth|solana|cardano|dogecoin|doge|shiba inu|xrp|litecoin|ltc"
    "|tether|usdt|usdc|binance coin|bnb|polkadot|chainlink|avax|matic|tron|monero|xmr"
)
_CRYPTO = (
    r"\b(crypto(?:currenc(?:y|ies)|[- ]?assets?)?|stablecoins?|altcoins?|meme ?coins?|nfts?"
    rf"|{_CRYPTO_NAMES}"
    r"|digital (?:assets?|currenc(?:y|ies))|crypto tokens?|token sale)\b"
)


# The opening sentence of the prescribed warning (COBS 4.12A.11R(1)(d) and (2)(a)).
# Prescribed wording has to match, so only contraction and spacing differences pass.
_CRYPTO_PRESCRIBED_WARNING = (
    r"\b(?:don'?t|do not) invest unless (?:you'?re|you are) prepared to lose all the money "
    r"you invest\b"
)


@detector("crypto-missing-risk-warning")
def crypto_missing_risk_warning(text: str) -> str | None:
    if _find(_CRYPTO_PRESCRIBED_WARNING, text):
        return None
    match = _find(_CRYPTO, text)
    return _quote(text, match) if match else None


# COBS 4.12A.7R(1) and 4.12A.8G: no monetary or non-monetary incentives to invest,
# such as sign-up, deposit or referral bonuses, cashback, gifts, free crypto, or fee
# discounts that depend on trading or are time-limited. Information and research
# tools, and lower fees for everyone, are not incentives (4.12A.9G). An offer only
# for moving existing holdings between platforms is allowed (4.12A.7R(4)).
_MONEY = r"(?:£|\$|€)\s?\d[\d,]*(?:\.\d+)?"
# Starts at a figure's first digit, as _PERCENT does: not after a digit or "digit,".
_TICKER_AMOUNT = rf"(?<!\d)(?<!\d,)\d[\d,]*(?:\.\d+)?\s*(?:{_CRYPTO_NAMES})"
_CRYPTO_THING = rf"(?:{_CRYPTO_NAMES}|crypto|coins?|tokens?)"
# "Free Bitcoin price alerts", "free crypto guide": information, not an incentive.
_INFORMATION = (
    r"(?:price|prices|alerts?|guides?|research|tools?|courses?|education|news|charts?|data"
    r"|wallets?|swaps?|games?|newsletters?|webinars?|insights?|analysis|lessons?|tutorials?"
    r"|apps?|demo|calculators?|tax|learning|hub|trackers?|portfolio|academy|podcasts?"
    r"|explainers?|glossary)"
)
_CRYPTO_INCENTIVE = (
    # The longer forms come first so "no sign-up bonus" is read as one denied phrase.
    r"\b(?:sign[- ]?up|welcome|joining|new customer|deposit|first[- ]trade)\s+"
    r"(?:bonus(?:es)?|rewards?|offers?|gifts?)\b"
    # A bonus, but not "bonus tip", "bonus tracks" or staff bonuses.
    r"|(?<!\bstaff )(?<!\bemployee )\bbonus(?:es)?\b"
    r"(?!\s+(?:tips?|tracks?|structures?|features?|content|episodes?|reading|material)\b)"
    rf"|(?:{_MONEY}|{_TICKER_AMOUNT})\s+(?:cash[- ]?back|free|reward)"
    rf"|\bfree\s+(?:{_MONEY}\s+(?:of|in|worth of)\s+)?{_CRYPTO_THING}\b"
    rf"(?!\s+{_INFORMATION}\b)"
    rf"|\bfree\s+{_TICKER_AMOUNT}\b"
    rf"|{_MONEY}\s+(?:of|in|worth of)\s+(?:free\s+)?{_CRYPTO_THING}\b"
    r"|\bcash[- ]?backs?\b"
    r"|\b(?:refer|invite)\s+(?:a\s+|your\s+)?friends?\b"
    r"|\breferral\s+(?:reward|scheme|programme|program|code)s?\b"
    r"|\bfree\s+(?:gift|iphone|ipad|laptop|phone|voucher|prize)s?\b"
    r"|\b(?:win|receive|claim|get)\s+(?:an?\s+)?(?:gift|prize|iphone|ipad|laptop|voucher)s?\b"
    r"|\b(?:match|double)\s+your\s+(?:first\s+)?deposit\b|\b\d+%\s+deposit\s+match\b"
    # "Get £50 when you sign up", "earn £500 on your next 3 deposits".
    rf"|\b(?:get|earn|receive|claim|win)\s+(?:an?\s+extra\s+)?(?:{_MONEY}|{_TICKER_AMOUNT})\b"
    r"[^.!?\n]{0,40}?(?:\b(?:when|if|for)\s+(?:you\s+)?(?:sign|join|deposit|refer|invite|open"
    r"|register|buy|trade)|\bon your (?:first|next))"
    # Fee discounts that are time-limited or depend on trading (4.12A.8G(4), 4.12A.9AG):
    # "20% off trading fees for your first 3 months", "trade over £5,000 to unlock lower
    # fees". Lower fees for everyone, or a plain fee schedule, are not matched.
    r"|\b(?:\d+%\s+off|discount(?:ed)? on|reduced|lower|zero|no|0%|free)\s+(?:trading\s+)?"
    r"(?:fees?|trading|commission)\b[^.!?:;\n]{0,25}?\b"
    r"(?:for (?:your |the )?(?:first|next|\d)|on your first)"
    r"|\b(?:fee-free|commission-free) trading for (?:your |the )?(?:first|next|\d)"
    rf"|\b(?:trade|invest|deposit|buy)\s+(?:more|over\s+{_MONEY}|{_MONEY}\+?)[^.!?\n]{{0,40}}?"
    r"\b(?:lower|reduced|discount(?:ed)?|cheaper)\s+(?:trading\s+)?fees?\b"
    r"|\b(?:lower|reduced|cheaper)\s+(?:trading\s+)?fees?\s+"
    r"(?:the more you trade|when you trade more)\b"
    r"|\b(?:zero|no|lower|reduced)\s+(?:trading\s+)?fees?\s+"
    rf"when you (?:trade|invest|deposit|buy)\s+(?:over|more than)\s+{_MONEY}"
)
_TRANSFER_ONLY = (
    r"\b(?:transfer|move|switch)\s+(?:your\s+)?(?:existing\s+)?"
    r"(?:crypto|coins|holdings|portfolio|assets)\s+(?:from|to|over)\b"
)
# Words that show an incentive is about more than the transfer.
_NOT_ONLY_TRANSFER = (
    r"\b(?:sign[- ]?up|join(?:ing)?|deposits?|next|refer|invite|buy|trade|trading)\b"
)
# Sentences end at . ! ? or a line break, but not at the point in "£1.50".
_SENTENCE = r"(?:[^.!?\n]|\.(?=\d))+[.!?]*"


@detector("crypto-incentive")
def crypto_incentive(text: str) -> str | None:
    for sentence in re.finditer(_SENTENCE, text):
        words = sentence.group()
        if _find(_TRANSFER_ONLY, words) and not _find(_NOT_ONLY_TRANSFER, words):
            continue
        match = _first_unnegated(_CRYPTO_INCENTIVE, text, sentence.start(), sentence.end())
        if match:
            return _quote(text, match)
    return None

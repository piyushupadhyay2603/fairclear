"""Long or odd input mustn't make the checks slow. A pattern that starts with a run of
digits, retried from every digit, takes time that grows with the square of the length:
100,000 digits once took about 15 minutes."""

import time

import pytest

from fairclear import check

ALL = ["credit", "investment", "crypto"]
LENGTH = 100_000


@pytest.mark.parametrize(
    "unit",
    [
        # These took minutes before figures were anchored at their first digit.
        "1",
        "0",
        "1,",
        "1,2,3 ",
        "12 BTC ",
        # Before sentences were found once per check, not once per amount.
        "£1 a month. ",
        "£5 a week on finance. ",
        # Many amounts in copy that isn't about credit, in one sentence or many.
        "from £1 a month ",
        "£1 pcm ",
        "from £1 a month, ",
        # Other shapes that are fine today, kept as guards.
        "1.",
        "£1",
        "1%",
        "+1",
        "apr 1",
        "returned 1",
        "x",
        " ",
    ],
)
def test_long_repetitive_text_is_checked_quickly(unit):
    text = (unit * (LENGTH // len(unit) + 1))[:LENGTH]
    start = time.perf_counter()
    check(text, ALL)
    # Well under a second today; the limit leaves room for slow CI machines.
    assert time.perf_counter() - start < 5


@pytest.mark.parametrize(
    ("text", "regime", "rule"),
    [
        ("Rates from 12345.6% APR", "credit", "apr-not-labelled-representative"),
        ("Our fund returned 9.2% last year.", "investment", "past-performance-without-warning"),
        ("Claim 1,000 DOGE free today", "crypto", "crypto-incentive"),
        ("Get 0.01 BTC free", "crypto", "crypto-incentive"),
        ("Guaranteed\x00 approval for everyone", "credit", "guaranteed-credit"),
        ("Guaranteed\x07\x1b approval for everyone", "credit", "guaranteed-credit"),
        # Form feed (a PDF page break) and other whitespace controls still split words.
        ("Guaranteed\x0capproval for everyone", "credit", "guaranteed-credit"),
        ("Guaranteed\x1fapproval for everyone", "credit", "guaranteed-credit"),
        ("Guaranteed\x0bapproval for everyone", "credit", "guaranteed-credit"),
        # A sign belongs to its figure.
        ("Our fund returned +12.5% last year.", "investment", "past-performance-without-warning"),
    ],
)
def test_figures_and_control_characters_still_match(text, regime, rule):
    assert rule in [f.rule_id for f in check(text, regime).findings]

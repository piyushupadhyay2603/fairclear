"""Stress tests: hand-written cases from tests/data/stress.yaml, the same cases
reworded in ways that must not change the answer, odd inputs, and inputs built to
make the patterns slow."""

import time
from collections import Counter
from pathlib import Path

import pytest
import yaml

from fairclear import Regime, check, load_rules

DATA = yaml.safe_load((Path(__file__).parent / "data" / "stress.yaml").read_text(encoding="utf-8"))
CASES = DATA["cases"]
ADS = DATA["ads"]
RULES = {rule.id: rule for rule in load_rules()}
DETECTOR_RULES = sorted(rule_id for rule_id, rule in RULES.items() if rule.kind.value == "detector")


def _regime(case: dict) -> Regime:
    return Regime(case.get("regime") or RULES[case["rule"]].regimes[0].value)


def _fires(text: str, case: dict) -> bool:
    return case["rule"] in {f.rule_id for f in check(text, [_regime(case)]).findings}


def _params(cases):
    for case in cases:
        marks = [pytest.mark.xfail(strict=True, reason=case["gap"])] if case.get("gap") else []
        yield pytest.param(case, id=case["id"], marks=marks)


# ---- the data file itself ----


def test_ids_are_unique():
    ids = [c["id"] for c in CASES] + [a["id"] for a in ADS]
    assert [i for i, n in Counter(ids).items() if n > 1] == []


def test_cases_are_well_formed():
    for case in CASES:
        assert case["rule"] in RULES, case["id"]
        assert case["expect"] in ("fire", "clear"), case["id"]
        assert case["cat"] in (
            "canonical",
            "web",
            "negation",
            "homonym",
            "boundary",
            "hygiene",
            "adversarial",
            "crossrule",
        ), case["id"]
        assert _regime(case).value in [r.value for r in RULES[case["rule"]].regimes], case["id"]


@pytest.mark.parametrize("rule_id", DETECTOR_RULES)
def test_every_detector_rule_is_covered_both_ways(rule_id):
    expects = Counter(c["expect"] for c in CASES if c["rule"] == rule_id)
    assert expects["fire"] >= 5, f"{rule_id}: only {expects['fire']} must-fire cases"
    assert expects["clear"] >= 4, f"{rule_id}: only {expects['clear']} must-clear cases"


# ---- the cases ----


@pytest.mark.parametrize("case", list(_params(CASES)))
def test_case(case):
    assert _fires(case["text"], case) == (case["expect"] == "fire")


@pytest.mark.parametrize("ad", ADS, ids=[a["id"] for a in ADS])
def test_full_ad(ad):
    found = {f.rule_id for f in check(ad["text"], [Regime(ad["regime"])]).findings}
    assert found == set(ad["expect"])


# ---- rewordings that must not change the answer ----

_CURLY = str.maketrans({"'": "\u2019", '"': "\u201c"})

VARIANTS = {
    "upper": str.upper,
    "curly-quotes": lambda t: t.translate(_CURLY),
    "nbsp": lambda t: t.replace(" ", "\u00a0"),
    "double-spaces": lambda t: t.replace(" ", "  "),
    "crlf": lambda t: t.replace("\n", "\r\n"),
    "padding": lambda t: f"\n\n   {t}   \n\n",
    "bom": lambda t: "\ufeff" + t,
}


@pytest.mark.parametrize("variant", sorted(VARIANTS))
@pytest.mark.parametrize("case", [c for c in CASES if not c.get("gap")], ids=lambda c: c["id"])
def test_case_survives_rewording(case, variant):
    if variant in case.get("skip_variants", []):
        pytest.skip("this rewording changes the meaning of this case")
    text = VARIANTS[variant](case["text"])
    assert _fires(text, case) == _fires(case["text"], case)


# ---- odd inputs ----

ODD_INPUTS = [
    "",
    " ",
    "\n\n\n",
    ".",
    "%",
    "APR",
    "0%",
    "£",
    "😀" * 50,
    "\x00\x01\x02 loans \x7f",
    "\u202eloans at 9.9% APR",  # right-to-left override
    "l\u200bo\u200ba\u200bn\u200bs",  # zero-width spaces
    "Bitcoin" * 500,
    "9" * 5000 + "% APR",
]


@pytest.mark.parametrize("text", ODD_INPUTS, ids=range(len(ODD_INPUTS)))
@pytest.mark.parametrize("regime", list(Regime), ids=lambda r: r.value)
def test_odd_input_does_not_crash(text, regime):
    result = check(text, [regime])
    assert all(f.rule_id in RULES for f in result.findings)


def test_empty_text_has_no_findings():
    assert check("", list(Regime)).findings == []


# ---- inputs built to make regexes slow (catastrophic backtracking) ----

SLOW_INPUTS = {
    "repeated-apr-words": "APR representative variable typical " * 3000,
    "repeated-percent": "9.9% " * 5000,
    "repeated-rates": "rate rate rate may " * 3000,
    "long-no-punctuation": "borrow money cash funds loans credit " * 3000,
    "spaces": " " * 50000 + "APR 9%",
    "digits-dots": "1." * 20000,
    "dont-chain": "don't offer " * 3000 + "risk-free",
    "nested-words": "no " + "bonus, " * 3000 + "or cashback",
    "many-lines": "APR\n" * 10000,
    "one-long-word": "a" * 100000,
}


@pytest.mark.parametrize("name", sorted(SLOW_INPUTS))
def test_long_input_runs_quickly(name):
    start = time.perf_counter()
    check(SLOW_INPUTS[name], list(Regime))
    assert time.perf_counter() - start < 3.0

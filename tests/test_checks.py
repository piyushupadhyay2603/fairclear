import pytest

from fairclear import Regime, check, load_rules

FULL_EXAMPLE = (
    "Representative example: borrow £5,000 over 36 months at 9.9% APR (fixed). "
    "36 monthly repayments of £160.53. Total amount payable £5,779.08."
)


def rule_ids(text: str, *regimes: Regime) -> set[str]:
    return {f.rule_id for f in check(text, list(regimes)).findings}


def test_rule_pack_loads_and_every_detector_exists():
    from fairclear.detectors import get_detector

    rules = load_rules()
    assert rules
    for rule in rules:
        if rule.kind == "detector":
            get_detector(rule.detector or rule.id)


@pytest.mark.parametrize(
    "text",
    [
        "Borrow up to £5,000 at 9.9% APR.",
        "Loans with an interest rate of 12% for everyone.",
    ],
)
def test_rate_without_representative_example(text):
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


def test_rate_with_representative_example_passes():
    text = "Representative example: borrow £5,000 over 3 years at 9.9% APR (fixed)."
    assert "rate-without-representative-example" not in rule_ids(text, Regime.CREDIT)


def test_credit_rule_ignored_for_investments():
    assert "rate-without-representative-example" not in rule_ids("9.9% APR", Regime.INVESTMENT)


# Regression tests from the first deep-review-cheap run (F1-F8).


@pytest.mark.parametrize(
    "text", ["Borrow at 9.9% fixed.", "Loans from 9.9 per cent.", "Rates from 9.9%."]
)
def test_f4_other_rate_wording_is_detected(text):
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text", ["Save 20% April sale on loans.", "10% payback on spend.", "5% rated by customers."]
)
def test_f3_word_prefixes_are_not_rates(text):
    assert "rate-without-representative-example" not in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    ["Representative 9.9% APR.", "9.9% APR - our representative will call you."],
)
def test_f6_the_word_representative_alone_is_not_an_example(text):
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


def test_f6_full_representative_example_passes():
    assert "rate-without-representative-example" not in rule_ids(FULL_EXAMPLE, Regime.CREDIT)


# Regression tests from the second deep-review-cheap run.


def test_r2_f3_apr_before_figure_counts():
    text = "Representative example: borrow £1,200 over 12 months. Representative APR 29.9%."
    assert "rate-without-representative-example" not in rule_ids(text, Regime.CREDIT)


def test_r2_f4_representative_must_label_the_example():
    text = "Borrow £5,000 over 3 years at 9.9% APR. Speak to a representative."
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text", ["0% for 12 months on all purchases!", "Pay 0% on balance transfers"]
)
def test_r2_f7_bare_zero_percent_is_detected(text):
    # CONC 3.5.3R(2A): 0% offers may be exempt, so they get the warning-level rule.
    ids = rule_ids(text, Regime.CREDIT)
    assert "zero-rate-without-representative-example" in ids
    assert "rate-without-representative-example" not in ids


def test_zero_rate_with_a_non_zero_rate_is_the_breach_rule_only():
    ids = rule_ids("0% for 6 months, then 24.9% APR variable.", Regime.CREDIT)
    assert ids == {"rate-without-representative-example"}


def test_r2_f7_ten_percent_is_not_zero_percent():
    assert "rate-without-representative-example" not in rule_ids("10% off fees", Regime.CREDIT)


def test_r2_f8_evidence_is_whole_words_on_one_line():
    text = (
        "Great deal for everyone this summer, a long sale at 9.9% APR.\n"
        "Terms apply to all customers who qualify today."
    )
    evidence = check(text, [Regime.CREDIT]).findings[0].evidence
    assert "\n" not in evidence
    assert evidence.startswith("…") and evidence.endswith("…")
    words = evidence.strip("…").split()
    assert all(word in text.split() for word in words)


@pytest.mark.parametrize("regimes", [Regime.CREDIT, "credit", ["credit"]])
def test_r2_check_accepts_a_single_regime(regimes):
    assert check("Borrow at 9.9% APR.", regimes).findings


# reported examples, variants of the same family, inputs that must pass, and near-misses.


@pytest.mark.parametrize(
    "text",
    [
        "Borrow £5,000 over 36 months at 9.9% APR representative. Total amount payable £5,779.",
        "Borrow £5,000 over 36 months. 9.9% APR (representative). Total amount payable £5,779.",
    ],
)
def test_r3_f4_representative_apr_alone_is_not_a_labelled_example(text):
    # CONC 3.5.5R(5)(b): the example itself needs the words "representative example".
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "Representative example: borrow £5,000 over 36 months at 9.9% APR representative. "
        "Total amount payable £5,779.",
        "Representative example: £1,200 credit limit, purchase rate 24.9% p.a. (variable), "
        "24.9% APR representative (variable).",
    ],
)
def test_r3_f4_labelled_examples_pass(text):
    assert "rate-without-representative-example" not in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "Borrow £5,000 over 3 years at 9.9% APR. Speak to a representative.",
        "Borrow £5,000 over 3 years at 9.9% APR, call our representative today.",
    ],
)
def test_r3_f4_near_miss_representative_not_labelling_the_apr(text):
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text", ["0% arrangement fee on all loans.", "0% for 12 months on purchases."]
)
def test_r3_f5_zero_percent_cost_of_credit_figures_are_flagged_on_purpose(text):
    # CONC 3.5.4G(1): fees and charges are amounts relating to the cost of credit.
    assert "zero-rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


def test_r3_f8_rule_pack_loads_as_utf8(monkeypatch):
    import locale

    monkeypatch.setattr(locale, "getpreferredencoding", lambda *args: "ascii")
    assert load_rules()

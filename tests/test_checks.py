import pytest
from typer.testing import CliRunner

from fairclear import Regime, check, load_rules
from fairclear.cli import app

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


def test_benefit_without_risk():
    assert "benefit-without-risk" in rule_ids("Earn up to 8% a year.", Regime.INVESTMENT)


def test_benefit_with_risk_passes():
    text = "Earn up to 8% a year. Capital at risk: you may get back less than you invest."
    assert "benefit-without-risk" not in rule_ids(text, Regime.INVESTMENT)


def test_absolute_safety_claim():
    assert "absolute-safety-claim" in rule_ids("Guaranteed returns, risk-free!", Regime.INVESTMENT)


def test_crypto_missing_risk_warning():
    assert "crypto-missing-risk-warning" in rule_ids("Buy Bitcoin in seconds.", Regime.CRYPTO)


def test_crypto_with_risk_warning_passes():
    text = "Buy Bitcoin. Don't invest unless you're prepared to lose all the money you invest."
    assert "crypto-missing-risk-warning" not in rule_ids(text, Regime.CRYPTO)


def test_judgement_rules_are_skipped_not_run():
    report = check("Hello", [Regime.CREDIT])
    assert "fair-clear-not-misleading" in report.skipped
    assert report.passed


def test_cli_exit_code_and_output(tmp_path):
    promo = tmp_path / "promo.txt"
    promo.write_text("Borrow at 9.9% APR today.")
    result = CliRunner().invoke(app, ["check", str(promo), "--regime", "credit"])
    assert result.exit_code == 1
    assert "CONC 3.5.5R" in result.output

    promo.write_text(FULL_EXAMPLE)
    result = CliRunner().invoke(app, ["check", str(promo), "--regime", "credit"])
    assert result.exit_code == 0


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


def test_f2_boasting_is_not_a_risk_warning():
    ids = rule_ids("Earn 10% returns - you can't lose money.", Regime.INVESTMENT)
    assert {"benefit-without-risk", "absolute-safety-claim"} <= ids


def test_f2_returns_not_guaranteed_is_a_risk_warning():
    text = "Earn up to 8% a year. Returns are not guaranteed."
    assert "benefit-without-risk" not in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text",
    ["Guaranteed 8% return.", "100% safe.", "Your money is guaranteed.", "Zero hassle, no risk."],
)
def test_f5_absolute_claim_variants(text):
    assert "absolute-safety-claim" in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text", ["This is not risk-free.", "Returns are not guaranteed.", "It is never risk-free."]
)
def test_f5_negated_claims_are_not_flagged(text):
    assert "absolute-safety-claim" not in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "warning",
    [
        "Don't invest unless you're prepared to lose all the money you invest.",
        "Do not invest unless you are prepared to lose all the money you invest.",
        "Don\u2019t invest unless you\u2019re prepared to lose all the money you invest.",
    ],
)
def test_f7_prescribed_crypto_warning_accepted(warning):
    # COBS 4.12A.11R(1)(d) and (2)(a)
    assert "crypto-missing-risk-warning" not in rule_ids(f"Buy Bitcoin. {warning}", Regime.CRYPTO)


@pytest.mark.parametrize(
    "warning",
    [
        "Only invest if you're prepared to lose all the money you invest.",
        "Don't invest unless you're prepared to lose all your money.",
        "Crypto is risky, you could lose money.",
    ],
)
def test_f7_reworded_crypto_warning_is_not_the_prescribed_one(warning):
    assert "crypto-missing-risk-warning" in rule_ids(f"Buy Bitcoin. {warning}", Regime.CRYPTO)


@pytest.mark.parametrize(
    "text",
    [
        "Turn £100 into £10k with Solana.",  # reported
        "Buy Dogecoin and Shiba Inu today.",
        "Swap XRP for USDC in one tap.",
        "Stack sats? Try Litecoin.",
        "The next big memecoin is here.",
        "Earn yield on your Tether.",
    ],
)
def test_crypto_coin_names_are_recognised(text):
    assert "crypto-missing-risk-warning" in rule_ids(text, Regime.CRYPTO)


@pytest.mark.parametrize(
    "text",
    [
        "Connect the dots and link your accounts.",
        "Book a sol y sombra holiday with our travel card.",
        "Our near-instant transfers ripple across the avalanche of polygon designs.",
        "Ada from our team will call you.",
    ],
)
def test_crypto_words_that_are_also_english_are_not_coins(text):
    assert "crypto-missing-risk-warning" not in rule_ids(text, Regime.CRYPTO)


def test_f7_crypto_keywords():
    assert "crypto-missing-risk-warning" in rule_ids("Buy digital assets today.", Regime.CRYPTO)
    assert "crypto-missing-risk-warning" not in rule_ids("Collect loyalty tokens.", Regime.CRYPTO)


@pytest.mark.parametrize("make_path", ["missing", "directory", "not_utf8"])
def test_f1_unreadable_input_exits_2_not_1(tmp_path, make_path):
    path = tmp_path / "promo.txt"
    if make_path == "directory":
        path.mkdir()
    elif make_path == "not_utf8":
        path.write_bytes(b"\xff\xfe Borrow at 9.9% APR")
    result = CliRunner().invoke(app, ["check", str(path), "--regime", "credit"])
    assert result.exit_code == 2
    assert "can't read" in result.output


def test_f8_stdin_and_json():
    import json

    result = CliRunner().invoke(
        app, ["check", "-", "-r", "credit", "--json"], input="Borrow at 9.9% APR."
    )
    assert result.exit_code == 1
    report = json.loads(result.output)
    assert report["findings"][0]["rule_id"] == "rate-without-representative-example"
    assert "fair-clear-not-misleading" in report["skipped"]


def test_f8_readme_sample_matches_cli_output():
    from pathlib import Path

    readme = (Path(__file__).parent.parent / "README.md").read_text(encoding="utf-8")
    sample = readme.split("```console\n", 1)[1].split("```", 1)[0]
    command, *expected = sample.splitlines()
    promo = command.split('echo "', 1)[1].split('" |', 1)[0]
    result = CliRunner().invoke(app, ["check", "-", "--regime", "credit"], input=promo)
    assert result.output.splitlines() == expected


# Regression tests from the second deep-review-cheap run.


@pytest.mark.parametrize(
    "text",
    [
        "Earn up to 8% a year. The value of your investments may go down as well as up.",
        "Earn up to 8% a year. Investments can go down as well as up.",
        "Earn up to 8% a year. You may not get back what you invest.",
    ],
)
def test_r2_f1_standard_risk_wording_counts(text):
    assert "benefit-without-risk" not in rule_ids(text, Regime.INVESTMENT)


def test_r2_f2_fca_crypto_warning_counts_as_risk_warning():
    text = (
        "Earn 5% staking rewards on Bitcoin. "
        "Don't invest unless you're prepared to lose all the money you invest."
    )
    assert rule_ids(text, Regime.CRYPTO) == set()


def test_r2_f3_apr_before_figure_counts():
    text = "Representative example: borrow £1,200 over 12 months. Representative APR 29.9%."
    assert "rate-without-representative-example" not in rule_ids(text, Regime.CREDIT)


def test_r2_f4_representative_must_label_the_example():
    text = "Borrow £5,000 over 3 years at 9.9% APR. Speak to a representative."
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text", ["Not only risk-free, but high-yield!", "Why not try risk-free investing?"]
)
def test_r2_f5_rhetorical_not_is_not_negation(text):
    assert "absolute-safety-claim" in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text", ["No investment is risk-free.", "There is no such thing as risk-free investing."]
)
def test_r2_f6_denials_are_not_claims(text):
    assert "absolute-safety-claim" not in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text", ["0% for 12 months on all purchases!", "Pay 0% on balance transfers"]
)
def test_r2_f7_bare_zero_percent_is_detected(text):
    # CONC 3.5.3R(2A): 0% offers may be exempt, so they get the warning-level rule.
    ids = rule_ids(text, Regime.CREDIT)
    assert "zero-rate-without-representative-example" in ids
    assert "rate-without-representative-example" not in ids


def test_zero_rate_with_a_non_zero_rate_is_the_breach_rule_only():
    ids = rule_ids("0% for 6 months, then 24.9% APR representative variable.", Regime.CREDIT)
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


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # reported: the quote ends a sentence, so the ellipsis is set apart
        (
            "Earn up to 8% a year with Bitcoin. Guaranteed returns!",
            "Earn up to 8% a year with Bitcoin. …",
        ),
        # variant: the quote starts a sentence
        (
            "Welcome aboard. Our brand new account is here. Earn 8% now.",
            "… Our brand new account is here. Earn 8% now.",
        ),
        # near-miss: cut mid-sentence on both sides keeps the ellipsis joined
        (
            "Join thousands of happy savers who earn up to 8% a year with our managed portfolios",
            "…thousands of happy savers who earn up to 8% a year with our managed…",
        ),
    ],
)
def test_evidence_ellipsis_is_not_glued_to_sentence_punctuation(text, expected):
    findings = check(text, [Regime.INVESTMENT]).findings
    evidence = next(f.evidence for f in findings if f.rule_id == "benefit-without-risk")
    assert evidence == expected
    assert ".…" not in evidence and "!…" not in evidence


@pytest.mark.parametrize("regimes", [Regime.CREDIT, "credit", ["credit"]])
def test_r2_check_accepts_a_single_regime(regimes):
    assert check("Borrow at 9.9% APR.", regimes).findings


# Regression tests from the third deep-review-cheap run, written in fix mode:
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
    "text",
    [
        "Earn up to 8% a year. Remember: there are no guaranteed returns.",
        "Earn up to 8% a year. There is no risk-free investment.",
        "Earn up to 8% a year. There's no guarantee you'll get your money back.",
    ],
)
def test_r3_f2_no_before_a_claim_is_a_denial_and_a_warning(text):
    assert rule_ids(text, Regime.INVESTMENT) == set()


@pytest.mark.parametrize("text", ["Zero fees, no risk!", "Guaranteed returns with no fees."])
def test_r3_f2_near_miss_no_elsewhere_is_not_a_denial(text):
    assert "absolute-safety-claim" in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "warning",
    [
        "Investing involves risk.",
        "All investing involves some risk.",
        "Your money is at risk.",
        "Your capital is at risk.",
        "There is a risk of loss.",
        "There's a risk of losing some or all of your money.",
    ],
)
def test_r3_f3_common_risk_wording_counts(warning):
    assert "benefit-without-risk" not in rule_ids(
        f"Earn up to 8% a year. {warning}", Regime.INVESTMENT
    )


@pytest.mark.parametrize(
    "text",
    [
        "Earn up to 8% a year. This involves no risk.",
        "Earn up to 8% a year. Your money is never at risk.",
    ],
)
def test_r3_f3_near_miss_claims_are_not_warnings(text):
    assert "benefit-without-risk" in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text",
    [
        "This isn\u2019t risk-free.",  # curly apostrophe
        "These aren\u2019t risk\u2011free.",  # curly apostrophe and non-breaking hyphen
        "It\u2019s not risk\u2013free.",  # en dash
    ],
)
def test_r3_f1_lookalike_characters_are_normalised(text):
    assert "absolute-safety-claim" not in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize("text", ["You can\u2019t lose!", "Totally risk\u2011free."])
def test_r3_f1_lookalike_characters_still_detect_claims(text):
    assert "absolute-safety-claim" in rule_ids(text, Regime.INVESTMENT)


def test_r3_f1_evidence_keeps_positions_after_normalising():
    text = "Totally risk\u2011free returns. Earn now."
    evidence = check(text, [Regime.INVESTMENT]).findings[0].evidence
    assert "risk-free" in evidence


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


# Delta review after the third run.


@pytest.mark.parametrize(
    "text",
    [
        "Earn up to 8%. This involves little risk.",
        "Earn up to 8%. Minimal risk of loss.",
        "Earn up to 8%. Carries low risk.",
        "Earn up to 8%. There is negligible risk of losing money.",
    ],
)
def test_delta_minimising_risk_is_not_a_warning(text):
    assert "benefit-without-risk" in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text",
    [
        "Investing carries risk. Earn up to 9%.",
        "All investments carry some risk. Earn up to 9%.",
        "Risk of loss: earn up to 9%.",
        "Earn up to 9%. There is a risk of loss.",
    ],
)
def test_delta_carries_risk_and_risk_of_loss_are_warnings(text):
    assert "benefit-without-risk" not in rule_ids(text, Regime.INVESTMENT)


# Past performance (COBS 4.6.2R(4)).


@pytest.mark.parametrize(
    "text",
    [
        "Our funds returned 9% last year. Capital at risk.",  # reported
        "The portfolio has grown by 42% over the past five years.",
        "Up 18% in the last 12 months! Your capital is at risk.",
        "Over the last 3 years our fund averaged 7% a year. Capital at risk.",
        # review 5, M3: common forms that were missed
        "Returns of 12% last year. Capital at risk.",
        "5-year performance: +42.3%. Capital at risk.",
        "Returned 9 per cent last year. Capital at risk.",
        "Cumulative return 1yr 9.2% 3yr 24.5%. Capital at risk.",
        "Growth of 31% since launch. Capital at risk.",
        "Over the past 5 years our fund made 7% a year. Capital at risk.",
        # delta review: more factsheet and fund-update forms
        "Cumulative performance to 30 Nov 2025: 1yr +9.2%, 3yr +24.5%. Capital at risk.",
        "Annualised return since inception: 7.4%. Capital at risk.",
        "12% annualised returns over 5 years. Capital at risk.",
        "Our Growth Fund is up 14.2% year to date. Capital at risk.",
        "The fund beat inflation, returning 7% in 2025. Capital at risk.",
    ],
)
def test_past_performance_without_warning(text):
    assert "past-performance-without-warning" in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "warning",
    [
        "Past performance is not a reliable indicator of future results.",
        "Past performance is no guarantee of future returns.",
        "Past performance isn't a guide to future performance.",
        "Past performance should not be relied upon.",
        # review 5, M1: other common UK wordings
        "Past performance is not necessarily a guide to future performance.",
        "Past performance is not an indicator of future results.",
        "Past performance is not indicative of future results.",
        "Past performance should not be seen as a guide to future performance.",
        "Past performance does not guarantee future returns.",
        "Past returns are not a guide to the future.",
        "Past performance is not a reliable\nindicator of future results.",  # wrapped
    ],
)
def test_past_performance_with_warning_passes(warning):
    text = f"Our funds returned 9% last year. Capital at risk. {warning}"
    assert "past-performance-without-warning" not in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text",
    [
        "Earn up to 8% a year. Capital at risk.",  # a target, not a past figure
        "Aim for growth of 6% a year. Capital at risk.",
        "Last year we welcomed 50,000 new customers. Capital at risk.",  # no percentage
        # review 5, M2: figures that are not investment performance
        "Last year our fees fell by 0.2%. Capital at risk.",
        "Our analyst team grew 30% last year. Capital at risk.",
        "Customer numbers rose 15% in 2025. Capital at risk.",
        # review 5, M2: mentioning past performance without showing any
        "Don't judge a fund by past performance alone. Capital at risk.",
        "See our past performance below. Capital at risk.",
        # forward-looking returns with a period
        "Target returns of 8% a year over the next 5 years. Capital at risk.",
    ],
)
def test_forward_looking_or_non_return_figures_are_not_past_performance(text):
    assert "past-performance-without-warning" not in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text",
    [
        # review 5, M5: the prescribed warning wrapped or spaced oddly
        "Buy Bitcoin. Don't invest unless you're prepared to lose all the money\nyou invest.",
        "Buy Bitcoin. Don't invest unless you're prepared to lose all the money\r\nyou invest.",
        "Buy Bitcoin.  Don't  invest unless you're prepared to lose all the money you invest.",
        "Buy Bitcoin. Don't invest unless you're pre\u00adpared to lose all the money you invest.",
    ],
)
def test_crypto_warning_survives_line_breaks_and_invisible_characters(text):
    assert "crypto-missing-risk-warning" not in rule_ids(text, Regime.CRYPTO)


@pytest.mark.parametrize(
    "text",
    ["Shiba  Inu is up.", "Buy Shiba\nInu today.", "Buy shiba\ninu today.", "Bit\u200bcoin!"],
)
def test_crypto_names_survive_spacing_and_invisible_characters(text):
    assert "crypto-missing-risk-warning" in rule_ids(text, Regime.CRYPTO)


def test_near_miss_paraphrased_crypto_warning_still_fails_after_normalising():
    text = "Buy Bitcoin. Don't invest unless you're\nprepared to lose all your money."
    assert "crypto-missing-risk-warning" in rule_ids(text, Regime.CRYPTO)


def test_unverified_rule_is_marked_in_findings_and_cli(monkeypatch):
    import fairclear.engine

    rules = [
        rule.model_copy(update={"verified": False})
        if rule.id == "past-performance-without-warning"
        else rule
        for rule in load_rules()
    ]
    monkeypatch.setattr(fairclear.engine, "load_rules", lambda: rules)
    text = "Our funds returned 9% last year. Capital at risk."
    finding = next(
        f
        for f in check(text, [Regime.INVESTMENT]).findings
        if f.rule_id == "past-performance-without-warning"
    )
    assert finding.verified is False
    result = CliRunner().invoke(app, ["check", "-", "-r", "investment"], input=text)
    assert "(COBS 4.6.2R(4), COBS 4.5A.10R(4), reference not yet verified)" in result.output


def test_verified_rule_is_not_marked():
    result = CliRunner().invoke(
        app, ["check", "-", "-r", "credit"], input="Borrow at 9.9% APR representative."
    )
    assert "not yet verified" not in result.output


@pytest.mark.parametrize(
    "text",
    [
        # delta review: sentences that endorse past performance are not warnings
        "Returned 9% last year. Past performance is not a concern: it is a reliable guide.",
        "Our fund returned 9% last year. Past performance does not lie; it is an excellent guide.",
        "Our fund returned 9% last year. Past performance cannot be ignored, it is the best "
        "indicator of future results.",
    ],
)
def test_endorsing_past_performance_is_not_a_warning(text):
    assert "past-performance-without-warning" in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    ("text", "regime", "rule"),
    [
        # delta review: headings, bullets and paragraphs stay separate after normalising
        (
            "Personal loans\n\n- Cashback offer\n- Rates\n8.9% off your first month",
            Regime.CREDIT,
            "rate-without-representative-example",
        ),
        (
            "Our loans team is in Leeds\n\n5% of profits go to charity",
            Regime.CREDIT,
            "rate-without-representative-example",
        ),
        (
            "Borrowing made simple\n\n3% cashback on groceries with your card",
            Regime.CREDIT,
            "rate-without-representative-example",
        ),
        (
            "Our fund team\n\nSign-ups grew 40% last year. Capital at risk.",
            Regime.INVESTMENT,
            "past-performance-without-warning",
        ),
    ],
)
def test_line_and_paragraph_breaks_still_separate_matches(text, regime, rule):
    assert rule not in rule_ids(text, regime)


def test_wrapped_sentence_still_matches_across_a_line_break():
    text = "Borrow up to £5,000 at a rate\nof 9.9% APR."
    assert "rate-without-representative-example" in rule_ids(text, Regime.CREDIT)


# Guaranteed credit (CONC 3.3.3R(1)).


@pytest.mark.parametrize(
    "text",
    [
        "Guaranteed approval, apply today!",
        "Guaranteed loans up to £2,000.",
        "Approval guaranteed for everyone.",
        "100% acceptance rate.",
        "Everyone accepted, apply in minutes.",
        "All applicants approved.",
        "Fast cash loans with no credit checks.",
        "Bad credit? No problem!",
        "Bad credit welcome.",
        "Get a loan whatever your credit history.",
        "Credit regardless of your credit score.",
        "No refusals. Borrow up to £500.",
        "Guaranteed\u00a0approval.",
    ],
)
def test_guaranteed_credit(text):
    assert "guaranteed-credit" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "Credit is subject to status and affordability.",
        "We consider applications from people with bad credit.",
        "Approval is not guaranteed.",
        "We can't offer guaranteed approval to anyone.",
        "Checking your eligibility is a soft search and won't affect your credit score.",
        "No hard credit check to see your rate.",
        "Whatever your circumstances, our team is here to help.",
        "Everyone is welcome to apply. Credit subject to status.",
    ],
)
def test_responsible_credit_wording_is_not_guaranteed_credit(text):
    assert "guaranteed-credit" not in rule_ids(text, Regime.CREDIT)


def test_guaranteed_credit_only_runs_for_credit():
    assert "guaranteed-credit" not in rule_ids("Guaranteed approval!", Regime.INVESTMENT)


# Crypto incentives (COBS 4.12A.7R(1)).

_CRYPTO_WARNING = "Don't invest unless you're prepared to lose all the money you invest."


@pytest.mark.parametrize(
    "offer",
    [
        "Get £10 of free Bitcoin when you sign up.",
        "Free crypto for new users!",
        "Sign-up bonus: £20 in ETH.",
        "Claim your welcome bonus today.",
        "Refer a friend and you both get £50.",
        "Use your referral code for a reward.",
        "1% cashback in Bitcoin on every purchase.",
        "We'll match your first deposit up to £100.",
        "100% deposit bonus this week only.",
        "£25 bonus when you buy £100 of crypto.",
        "Earn free Dogecoin when you trade.",
    ],
)
def test_crypto_incentive(offer):
    text = f"Buy Bitcoin with us. {offer} {_CRYPTO_WARNING}"
    assert "crypto-incentive" in rule_ids(text, Regime.CRYPTO)


@pytest.mark.parametrize(
    "text",
    [
        "Free research tools and price alerts for all users.",
        "Low fees for everyone: 0.5% per trade.",
        "Transfer your existing crypto from another platform and we'll cover the fees.",
        "We don't offer sign-up bonuses or cashback.",
        "The app is free to download.",
        "Commission-free trading on our platform.",
    ],
)
def test_crypto_non_incentives_are_not_flagged(text):
    assert "crypto-incentive" not in rule_ids(
        f"Buy Bitcoin. {text} {_CRYPTO_WARNING}", Regime.CRYPTO
    )


def test_crypto_incentive_only_runs_for_crypto():
    assert "crypto-incentive" not in rule_ids("Sign-up bonus: £20!", Regime.INVESTMENT)


@pytest.mark.parametrize(
    "text",
    [
        "We can't promise it's risk-free.",  # review 5: speech-act denial
        "We never promise guaranteed returns.",
        "We do not guarantee that your capital is safe.",
    ],
)
def test_denied_promises_are_not_claims(text):
    assert "absolute-safety-claim" not in rule_ids(text, Regime.INVESTMENT)


@pytest.mark.parametrize(
    ("text", "regime", "rule"),
    [
        # near-miss: the denial is in an earlier sentence, so the claim stands
        ("We don't offer advice. Guaranteed returns!", Regime.INVESTMENT, "absolute-safety-claim"),
        ("We don't charge fees. Sign-up bonus: £20!", Regime.CRYPTO, "crypto-incentive"),
        ("We never give up on you. Guaranteed approval!", Regime.CREDIT, "guaranteed-credit"),
    ],
)
def test_denial_in_another_sentence_does_not_cancel_a_claim(text, regime, rule):
    assert rule in rule_ids(text, regime)


# Review 6 fixes.


@pytest.mark.parametrize(
    ("text", "regime", "rule"),
    [
        # A: a denial covers only its own clause
        (
            "We don't offer advice, but our fund is risk-free.",
            Regime.INVESTMENT,
            "absolute-safety-claim",
        ),
        (
            "We don't offer advice - your returns are guaranteed!",
            Regime.INVESTMENT,
            "absolute-safety-claim",
        ),
        (
            "We never give up - your money is guaranteed!",
            Regime.INVESTMENT,
            "absolute-safety-claim",
        ),
        ("We don't offer advice\n\nGuaranteed returns", Regime.INVESTMENT, "absolute-safety-claim"),
        ("We don't give up; guaranteed approval for all.", Regime.CREDIT, "guaranteed-credit"),
        (
            "Buy Bitcoin. We don't offer bonuses, but get a sign-up bonus of £20.",
            Regime.CRYPTO,
            "crypto-incentive",
        ),
    ],
)
def test_review6_denial_does_not_reach_the_next_clause(text, regime, rule):
    assert rule in rule_ids(text, regime)


@pytest.mark.parametrize(
    "offer",
    [
        # B: incentives listed in COBS 4.12A.8G that were missed
        "Win a free iPhone when you buy crypto.",
        "Join now and receive a gift card.",
        "Earn a bonus when you invite friends.",
        "Get 10 USDT free when you sign up.",
        "Get 2% cash-back in Bitcoin.",
        "Get 20% off trading fees for your first 3 months.",
        "Zero fees when you trade over £1,000.",
        # E: amounts with pence
        "Get a £1.50 bonus in Bitcoin.",
        "Get a £10.00 reward when you sign up.",
        # D: a transfer mentioned alongside an incentive that is about more than the transfer
        "Sign up bonus: £20, but transfer your crypto from Coinbase.",
        "Transfer your crypto from X to us and earn £500 on your next 3 deposits.",
    ],
)
def test_review6_crypto_incentives_now_caught(offer):
    text = f"Buy Bitcoin with us. {offer} {_CRYPTO_WARNING}"
    assert "crypto-incentive" in rule_ids(text, Regime.CRYPTO)


@pytest.mark.parametrize(
    "text",
    [
        # C: information and tools are not incentives
        "Free Bitcoin price alerts.",
        "Free crypto guide for beginners.",
        "Our free crypto research tools.",
        "Free token swaps for all users.",
        "Deposit limits apply.",
        # D: an offer only for moving existing holdings is allowed
        "Transfer your crypto to us and we'll pay your exit fees.",
        "Move your existing coins from another exchange and get £50 in Bitcoin.",
        # near-misses
        "Lower fees for everyone from 1 March.",
        "Our £1.50 fee is the same for every trade.",
    ],
)
def test_review6_crypto_non_incentives(text):
    assert "crypto-incentive" not in rule_ids(
        f"Buy Bitcoin. {text} {_CRYPTO_WARNING}", Regime.CRYPTO
    )


@pytest.mark.parametrize(
    "text",
    [
        # F: soft-search and quote wording, and unrelated "guaranteed" or "credit" phrases
        "No credit check required for a quote, a hard check happens later.",
        "No credit check to see your rate.",
        "Soft search: no credit check impact.",
        "Guaranteed cash back on every purchase with our card. Credit subject to status.",
        "No matter your credit needs, talk to us. Credit subject to status.",
        "Whatever your credit union membership, you can apply.",
        "Regardless of your credit limit, pay on time to avoid fees.",
    ],
)
def test_review6_guaranteed_credit_false_alarms(text):
    assert "guaranteed-credit" not in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        # G: plain claims that were missed
        "We accept everyone.",
        "Everyone's approved!",
        "Credit for everyone.",
        "No one refused.",
        "No matter your employment status, apply today.",
        "Loans regardless of your income.",
        "Guaranteed lending for all.",
        "Guaranteed to get a loan in minutes.",
        "Guaranteed cash loans.",
        # still caught after F
        "Instant loans, no credit checks!",
        "Whatever your credit, we'll lend.",
    ],
)
def test_review6_guaranteed_credit_now_caught(text):
    assert "guaranteed-credit" in rule_ids(text, Regime.CREDIT)


# Delta review after review 6.

_CW = "Don't invest unless you're prepared to lose all the money you invest."


@pytest.mark.parametrize(
    "text",
    [
        # a denied list covers every item
        "We have no sign-up bonus.",
        "There is no deposit bonus or cashback.",
        "We don't offer bonuses, free crypto or cashback.",
        "We don't offer: sign-up bonuses.",
        "We don't offer, promise or give a bonus.",
        "We never pay a bonus, cashback, or sign-up bonus.",
        # not incentives
        "Bonus tip: store your recovery phrase offline.",
        "Staff bonuses are not linked to customer trading volume.",
        "You can buy Bitcoin using Amazon gift cards.",
        "Free crypto learning hub.",
        "Free crypto portfolio tracker.",
        "No fees when you deposit by bank transfer.",
        "Zero fees when you trade Bitcoin.",
    ],
)
def test_delta6_crypto_not_incentives(text):
    assert "crypto-incentive" not in rule_ids(f"Buy Bitcoin. {text} {_CW}", Regime.CRYPTO)


@pytest.mark.parametrize(
    "text",
    [
        "Free trading for your first month.",
        "0% fees for the first 3 months.",
        "Trade over £5,000 a month to unlock lower fees.",
        "Lower fees the more you trade.",
        "Get £10\nwhen you sign up to trade crypto.",
        # a new clause after a comma is not covered by the denial
        "We don't offer advice, and you get a £20 bonus when you join.",
    ],
)
def test_delta6_crypto_incentives_caught(text):
    assert "crypto-incentive" in rule_ids(f"Buy Bitcoin. {text} {_CW}", Regime.CRYPTO)


@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("There is no such thing as a risk-free investment.", False),
        ("This is not a guaranteed return.", False),
        ("We don't offer advice, and our bonds are risk-free.", True),
        ("Zero risk investing for everyone.", True),
        ("You can not lose money with this portfolio.", True),
        ("You'll never lose money with us.", True),
    ],
)
def test_delta6_absolute_claims(text, flagged):
    assert ("absolute-safety-claim" in rule_ids(text, Regime.INVESTMENT)) is flagged


@pytest.mark.parametrize(
    ("text", "flagged"),
    [
        ("No credit check - get cash before payday!", True),
        ("No credit checks, apply to see if you're approved instantly.", True),
        ("No credit check needed, rate from 5%.", True),
        ("Guaranteed cash advance today.", True),
        ("Whatever your credit situation, you're approved.", True),
        ("This is not a guaranteed loan; every application is assessed.", False),
        ("Whatever your income level, our budgeting tool helps you plan.", False),
    ],
)
def test_delta6_guaranteed_credit(text, flagged):
    assert ("guaranteed-credit" in rule_ids(text, Regime.CREDIT)) is flagged


@pytest.mark.parametrize(
    ("text", "regime", "rule"),
    [
        # wrapped phrases with a capitalised continuation still match
        (
            "Loans at 9.9% APR.\nRepresentative\nExample: borrow £1,000 over 12 months at 9.9% APR "
            "(fixed). Total amount payable £1,052.",
            Regime.CREDIT,
            "rate-without-representative-example",
        ),
        (
            "Buy Bitcoin. Don't invest unless you're prepared to lose all the money\nYou invest.",
            Regime.CRYPTO,
            "crypto-missing-risk-warning",
        ),
    ],
)
def test_delta6_wrapped_capitalised_continuation(text, regime, rule):
    assert rule not in rule_ids(text, regime)


# APR labelled "representative" (CONC 3.5.9R(3)).


@pytest.mark.parametrize(
    "text",
    [
        "Credit card: 29.9% APR.",
        "Loans with an APR of 6.4%.",
        "APR 19.9% variable. Subject to status.",
        "Car finance from 7.9% APR (fixed).",
        "Representative 22.9% APR.\nBalance transfers at 24.9% APR.",
    ],
)
def test_apr_not_labelled_representative(text):
    assert "apr-not-labelled-representative" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "29.9% APR representative.",
        "Representative 29.9% APR (variable).",
        "Representative APR 19.9%.",
        "19.9% representative APR.",
        "Representative\n29.9% APR",
        "29.9% APR\n(representative)",
        "Apply today. No APR is shown here.",
        "Borrow £1,000 over 12 months.",
    ],
)
def test_apr_labelled_representative_passes(text):
    assert "apr-not-labelled-representative" not in rule_ids(text, Regime.CREDIT)


def test_apr_labelling_only_runs_for_credit():
    assert "apr-not-labelled-representative" not in rule_ids("29.9% APR.", Regime.INVESTMENT)


# Representative APR needed even without a rate (CONC 3.5.7R).


@pytest.mark.parametrize(
    "text",
    [
        # aimed at people who may find it hard to get credit
        "Bad credit? We can still help you borrow.",
        "Loans for people with poor credit.",
        "CCJs and defaults considered.",
        "Been refused elsewhere? Apply with us.",
        "Low credit score? Get a credit card today.",
        # an incentive to take the credit
        "Take out a loan and get a free iPad.",
        "Get £50 cashback when you take out a car finance deal.",
        "Buy now, pay nothing until next year.",
        "Enjoy a payment holiday on your new loan.",
        # a favourable comparison
        "Our loans are cheaper than the high street banks.",
        "The lowest rates in the UK on personal loans.",
        "Switch your card and save £300 a year.",
        # interest-free only for a period is not 0% APR credit
        "Interest-free for 12 months. Get a free gift when you buy on finance.",
        "No interest until 2028 on our sofas, plus a free gift with finance.",
        # a non-zero rate elsewhere means not all the credit is at 0%
        "Interest-free credit on sofas, or 9.9% on beds. Free gift with finance.",
        # loose "no interest" wording doesn't show a 0% APR
        "Bad credit welcome. No interest charged on our credit card.",
        "No interest, no fees, no catch. Bad credit considered for our loans.",
        "Our interest-free period lasts 12 months. Free gift with finance.",
    ],
)
def test_apr_required_without_rate(text):
    assert "apr-required-without-rate" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        # the APR is there
        "Bad credit considered. Representative 49.9% APR.",
        "Get £50 cashback. 19.9% APR representative.",
        # nothing that needs an APR
        "Apply online in five minutes.",
        "Borrow £1,000 to £25,000 over 1 to 7 years.",
        "Check your eligibility without affecting your credit score.",
        "No credit card needed to sign up.",
        "No credit check to see your rate.",
        # denied
        "We don't offer cashback or free gifts.",
        "There is no payment holiday on this loan.",
        # 0% APR credit is exempt (CONC 3.5.7R(3)(b))
        "Interest-free credit on all sofas. Get a free gift when you buy on finance.",
        "Spread the cost with interest free credit and get £50 cashback.",
        "0% interest finance. Free delivery and a free gift with every order.",
    ],
)
def test_apr_not_required(text):
    assert "apr-required-without-rate" not in rule_ids(text, Regime.CREDIT)


def test_apr_rules_are_verified():
    rules = {rule.id: rule for rule in load_rules()}
    assert rules["apr-not-labelled-representative"].verified is True
    assert rules["apr-required-without-rate"].verified is True


# Review 7 fixes.


def test_review7_zero_rate_and_unlabelled_apr_interact():
    ids = rule_ids("0% for 6 months, then 24.9% APR variable.", Regime.CREDIT)
    assert ids == {"rate-without-representative-example", "apr-not-labelled-representative"}


@pytest.mark.parametrize(
    "text",
    [
        "19.9% variable APR.",
        "19.9% fixed APR.",
        "19.9% typical APR.",
        "APR (variable) 19.9%.",
        "APR - 29.9%.",
        "APR up to 19.9%.",
        "29.9 per cent APR.",
        "Representative example: 24.9% APR (variable).",
    ],
)
def test_review7_apr_formats_are_recognised(text):
    assert "apr-not-labelled-representative" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "29.9% (representative) APR.",
        "29.9% APR rep.",
        "Rep. APR 12.9%.",
        "29.9 per cent APR representative.",
        "19.9% variable APR representative.",
    ],
)
def test_review7_labelled_aprs_pass(text):
    assert "apr-not-labelled-representative" not in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        # trigger words in other senses
        "Get your annual bonus early with a salary advance loan.",
        "Use your voucher code at checkout.",
        "Cheaper than you think! Loans from our team.",
        "Cheaper than ever: lovely shoes.",
        "Free gift wrapping on all orders.",
        "Default charges welcome you to the account settings page.",
        "Save 10% on insurance. Loans also available.",
        "Learn how a CCJ can affect your credit file.",
        # denials
        "We never lend to people with bad credit.",
        "We don't accept CCJs.",
        # an APR is shown, in any format
        "Bad credit? 29.9 per cent APR representative.",
        "Bad credit? Representative 19.9% variable APR.",
    ],
)
def test_review7_apr_not_required(text):
    assert "apr-required-without-rate" not in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "Declined elsewhere? Approved here.",
        "Loans for first-time borrowers.",
        "Rebuild your credit with a credit builder card.",
        "Struggling with credit? We can help with a loan.",
        "Loans for people with CCJs.",
        "Missed payments and defaults considered.",
        "Sign up for our credit card and get a £20 gift card.",
        "Earn a £100 Amazon voucher when your loan completes.",
        "Spend £500 on your new card and get £50 back.",
        "Our loans are cheaper than the big high street banks.",
        "The lowest rates in the UK.",
        "Switch your card and save £300 a year.",
        # a typical APR is not a representative APR
        "Bad credit? Our typical APR is 19.9%.",
    ],
)
def test_review7_apr_required(text):
    assert "apr-required-without-rate" in rule_ids(text, Regime.CREDIT)


# Delta review after review 7.


@pytest.mark.parametrize(
    ("text", "regime", "rule"),
    [
        # a refusal covers the next few words, not a later claim
        (
            "We don't consider your credit score, everyone is approved.",
            Regime.CREDIT,
            "guaranteed-credit",
        ),
        ("We don't lend to scammers, we accept everyone.", Regime.CREDIT, "guaranteed-credit"),
        ("We don't accept fees: we approve everyone.", Regime.CREDIT, "guaranteed-credit"),
        ("We don't approve fees and everyone is approved.", Regime.CREDIT, "guaranteed-credit"),
        (
            "We don't deal with fraud, risk-free investing.",
            Regime.INVESTMENT,
            "absolute-safety-claim",
        ),
        (
            "Buy Bitcoin. We don't accept cash, get £50 when you sign up. "
            "Don't invest unless you're prepared to lose all the money you invest.",
            Regime.CRYPTO,
            "crypto-incentive",
        ),
    ],
)
def test_delta7_denial_does_not_hide_a_later_claim(text, regime, rule):
    assert rule in rule_ids(text, regime)


@pytest.mark.parametrize(
    "text",
    [
        "WELCOME BONUS\nOpen a Platinum Card today. Terms apply.",
        "Sign-up bonus!\nApply for our new credit card in minutes.",
        "Cheaper than the banks.\nPersonal loans for you.",
        "Great loans. Welcome bonus: £100 when you join.",
        "Borrow £5,000. Win a £500 holiday!",
    ],
)
def test_delta7_credit_context_from_a_neighbouring_line(text):
    assert "apr-required-without-rate" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text", ["Ask your sales rep about 29.9% APR.", "Our rep can explain. 29.9% APR."]
)
def test_delta7_rep_in_another_sense_is_not_a_label(text):
    assert "apr-not-labelled-representative" in rule_ids(text, Regime.CREDIT)


def test_delta7_long_list_of_credit_problems_is_fast():
    import time

    start = time.perf_counter()
    rule_ids("ccj, " * 8000, Regime.CREDIT)
    assert time.perf_counter() - start < 1.0


# CONC 3.5.9R(1): "%APR" form.
@pytest.mark.parametrize(
    "text",
    [
        "Loans at APR 29.9% representative.",
        "Representative APR: 19.9%.",
        "APR - 34.9% representative.",
        "Representative APR from 12.9%.",
        "29.9 per cent APR representative.",
        "Credit card with a 22.9 percent variable APR representative.",
    ],
)
def test_apr_not_shown_as_percent_apr(text):
    assert "apr-not-shown-as-percent-apr" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "Representative 29.9% APR.",
        "19.9% APR representative (variable).",
        "22.9% variable APR representative.",
        "Rep. 12.9% APR.",
        "Borrow up to £5,000. No APR is shown in this post.",
        "The interest rate is 9.9% a year.",
    ],
)
def test_apr_shown_as_percent_apr(text):
    assert "apr-not-shown-as-percent-apr" not in rule_ids(text, Regime.CREDIT)


def test_percent_apr_form_is_credit_only():
    assert "apr-not-shown-as-percent-apr" not in rule_ids("APR 29.9%.", Regime.INVESTMENT)


# CONC 3.5.9R(2): "variable".
@pytest.mark.parametrize(
    "text",
    [
        "Representative 19.9% APR. This is a variable rate.",
        "Our card has a variable rate. Representative 24.9% APR.",
        "Representative 7.9% APR. Rates may go up or down.",
        "Representative 6.9% APR. The interest rate is subject to change.",
        "A loan that tracks the Bank of England base rate. 5.9% APR representative.",
    ],
)
def test_apr_not_labelled_variable(text):
    assert "apr-not-labelled-variable" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        # labelled
        "Our card has a variable rate. Representative 24.9% APR (variable).",
        "Variable interest. 19.9% variable APR representative.",
        "Rates may change. Representative 7.9% APR variable.",
        # nothing says the rate can change
        "Representative 29.9% APR.",
        "Fixed rate loan. Representative 6.4% APR.",
        "Your rate won't change for the whole term. Representative 6.4% APR.",
        # denied
        "The rate is not variable. Representative 6.4% APR.",
        # a rate that can change but no APR figure
        "Variable rate savings account paying 4.1% AER.",
    ],
)
def test_apr_labelled_variable_or_not_needed(text):
    assert "apr-not-labelled-variable" not in rule_ids(text, Regime.CREDIT)


# CONC 3.5.7R(1)(c) with CONC 3.5.8G(4): speed and ease claims.
@pytest.mark.parametrize(
    "text",
    [
        "Instant decision on personal loans.",
        "Need cash fast? Get the money in your account within minutes with our loans.",
        "Loans approved in 60 seconds.",
        "Same-day payouts on all our loans.",
        "Our loans pay out within minutes.",
        "Loans paid out in as little as 2 hours.",
        "Quick and easy loans for any purpose.",
        "BORROW UP TO £2,000\nDecision in seconds.",
    ],
)
def test_apr_missing_with_speed_claim(text):
    assert "apr-missing-with-speed-claim" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        # the APR is there
        "Instant decision on personal loans. Representative 19.9% APR.",
        # not about credit
        "Instant decision on your insurance quote.",
        "Same-day delivery on all orders.",
        "Apply for a loan online. Get a quote in 2 minutes.",
        "We aim to reply to loan queries within 2 hours.",
        # denied
        "We don't offer instant decisions on loans.",
        # 0% APR credit is exempt
        "Interest-free credit on sofas with an instant decision.",
    ],
)
def test_no_speed_claim_finding(text):
    assert "apr-missing-with-speed-claim" not in rule_ids(text, Regime.CREDIT)


def test_typical_apr_does_not_satisfy_speed_claim():
    text = "Loans approved in minutes. Typical 29.9% APR."
    assert "apr-missing-with-speed-claim" in rule_ids(text, Regime.CREDIT)


def test_new_apr_rules_are_verified_warnings():
    rules = {rule.id: rule for rule in load_rules()}
    for rule_id in (
        "apr-not-shown-as-percent-apr",
        "apr-not-labelled-variable",
        "apr-missing-with-speed-claim",
    ):
        assert rules[rule_id].verified is True
        assert rules[rule_id].severity.value == "warning"


# Review 8 fixes.
@pytest.mark.parametrize(
    "text",
    [
        # a correct "%APR" followed by another percentage
        "Representative 29.9% APR\n5% cashback on first spend.",
        "Representative 9.9% APR (variable) 2.5% arrangement fee.",
        "9.9% APR representative 10% deposit required.",
        "Representative 19.9% APR: 3% balance transfer fee.",
    ],
)
def test_percent_apr_followed_by_another_figure_is_fine(text):
    assert "apr-not-shown-as-percent-apr" not in rule_ids(text, Regime.CREDIT)


def test_word_first_does_not_cross_lines():
    # Reading across a line break caused false alarms ("29.9% APR\n5% cashback"), so a
    # label on the line above a figure is not treated as the word-first form.
    assert "apr-not-shown-as-percent-apr" not in rule_ids(
        "Representative APR\n29.9%", Regime.CREDIT
    )


@pytest.mark.parametrize(
    "text",
    [
        # personalised-rate wording is not a changeable rate
        "Representative 19.9% APR. Rate offered may vary depending on your circumstances.",
        "Representative 19.9% APR. The rate you are offered may change depending on your"
        " credit score.",
        "Representative 12.9% APR. The rate we offer you depends on your circumstances"
        " and may increase.",
        "Representative 9.9% APR. Rates may vary.",
        # questions and rhetoric
        "Why not a variable rate? Fixed is better. Representative 6.4% APR.",
        "Worried your rate could go up? Ours is fixed. Representative 6.4% APR.",
        # labelled on the next line
        "Representative 19.9% APR.\nVariable rate.",
        "Representative 19.9% APR\n(variable)",
    ],
)
def test_variable_not_needed_or_labelled(text):
    assert "apr-not-labelled-variable" not in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "Our rate is variable. Representative 29.9% APR.",
        "Rate: variable.\nRepresentative 24.9% APR.",
        "Interest rates are variable. Representative 22.9% APR.",
        "Representative 24.9% APR. The interest rate is variable.",
        # a label on a later line, after another sentence, doesn't count
        "Representative 19.9% APR. Apply today.\n\nVariable rate.",
    ],
)
def test_variable_rate_statements(text):
    assert "apr-not-labelled-variable" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        "Decision in principle in 60 seconds on our credit card.",
        "Instant decision in principle on personal loans.",
        "Instantly approved loans.",
        "Get approved instantly for a credit card.",
        "Instant-decision loans.",
        "Loans decided in five minutes.",
        "Get a decision on your loan in under 2 minutes.",
        "Loan funds in a couple of hours.",
        "Receive your loan in 1 hour.",
        "Get the loan within one hour of approval.",
        "Fast cash loans.",
        "Quick decisions on car finance.",
    ],
)
def test_more_speed_claims(text):
    assert "apr-missing-with-speed-claim" in rule_ids(text, Regime.CREDIT)


@pytest.mark.parametrize(
    "text",
    [
        # neighbouring "interest" or "rates" isn't enough credit context
        "Instant decision on car insurance. Low interest on premium.",
        "Instant decision on your travel insurance. Great rates for families.",
        # denied
        "Don't expect instant decisions on loans; we check carefully.",
        "Do not expect loans approved in minutes from us.",
        # time not about credit
        "Talk to an adviser instantly. We reply within minutes.",
        "Fast delivery on all orders. Spread the cost with our store card.",
        "Apply for a loan online in minutes.",
    ],
)
def test_speed_claim_false_alarms(text):
    assert "apr-missing-with-speed-claim" not in rule_ids(text, Regime.CREDIT)


def test_dont_expect_is_a_denial_only_in_its_clause():
    text = "Don't expect long waits, our loans pay out within minutes."
    assert "apr-missing-with-speed-claim" in rule_ids(text, Regime.CREDIT)


# Delta review fixes.
@pytest.mark.parametrize(
    ("text", "regime", "rule"),
    [
        # "don't expect" must not hide a claim later in the clause (shared negation list)
        (
            "We don't expect to refuse, guaranteed approval whatever your credit history.",
            Regime.CREDIT,
            "guaranteed-credit",
        ),
        (
            "Don't expect delays: guaranteed approval whatever your credit history.",
            Regime.CREDIT,
            "guaranteed-credit",
        ),
        (
            "Don't expect to lose money, risk-free investing.",
            Regime.INVESTMENT,
            "absolute-safety-claim",
        ),
        (
            "Don't expect delays: our loans pay out within minutes.",
            Regime.CREDIT,
            "apr-missing-with-speed-claim",
        ),
        # real variable statements that mention "offer" or "depend"
        (
            "Our variable rate depends on the Bank of England base rate. 19.9% APR.",
            Regime.CREDIT,
            "apr-not-labelled-variable",
        ),
        (
            "The rate can change depending on the base rate. Representative 19.9% APR.",
            Regime.CREDIT,
            "apr-not-labelled-variable",
        ),
        (
            "The interest rate we offer may change at any time. Representative 19.9% APR.",
            Regime.CREDIT,
            "apr-not-labelled-variable",
        ),
        (
            "Rates are variable and depend on your circumstances. Representative 19.9% APR.",
            Regime.CREDIT,
            "apr-not-labelled-variable",
        ),
        # an unrelated "variable" line below doesn't count as the label
        (
            "Rates may change.\nRepresentative 19.9% APR\nVariable annual fee waived.",
            Regime.CREDIT,
            "apr-not-labelled-variable",
        ),
        (
            "Rates may change.\nRepresentative 19.9% APR\n\nVariable",
            Regime.CREDIT,
            "apr-not-labelled-variable",
        ),
        # same-day payout
        ("Loans paid out the same day.", Regime.CREDIT, "apr-missing-with-speed-claim"),
        ("Credit. Money in your account same day.", Regime.CREDIT, "apr-missing-with-speed-claim"),
    ],
)
def test_delta_review_fires(text, regime, rule):
    assert rule in rule_ids(text, regime)


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        (
            "Use our quick loan calculator to see what you could borrow.",
            "apr-missing-with-speed-claim",
        ),
        (
            "Try our fast credit check tool, no impact on your score.",
            "apr-missing-with-speed-claim",
        ),
        ("Quick credit card comparisons.", "apr-missing-with-speed-claim"),
        ("Fast cash withdrawals from your credit card.", "apr-missing-with-speed-claim"),
        ("Quick decisions about your savings. Loans available.", "apr-missing-with-speed-claim"),
        (
            "We offer car insurance. Decision in 5 minutes. Pay monthly.",
            "apr-missing-with-speed-claim",
        ),
        (
            "Rates may change.\nVariable rate. Representative 19.9% APR.",
            "apr-not-labelled-variable",
        ),
        ("Rates may change.\nRepresentative 19.9% APR\nVariable rate", "apr-not-labelled-variable"),
    ],
)
def test_delta_review_does_not_fire(text, rule):
    assert rule not in rule_ids(text, Regime.CREDIT)

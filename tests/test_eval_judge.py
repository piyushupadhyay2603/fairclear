"""The judgement labels in corpus/, and the eval script that scores the judge.

Everything here runs offline, with fake judges.
"""

import importlib.util
import json
import sys
import time
from pathlib import Path

import pytest

from fairclear import Concern, JudgeError, Judgement, Regime, load_rules

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("eval_judge", ROOT / "scripts" / "eval_judge.py")
eval_judge = importlib.util.module_from_spec(spec)
sys.modules["eval_judge"] = eval_judge
spec.loader.exec_module(eval_judge)

F, U = "fair-clear-not-misleading", "consumer-understanding"
PROMOTIONS = eval_judge.load_corpus()
RULES = {rule.id: rule for rule in load_rules()}


def _flat(text):
    return " ".join(text.split()).casefold()


# The labels


def test_labels_cover_both_corpus_files_and_ids_are_unique():
    ids = [p["id"] for p in PROMOTIONS]
    assert len(ids) == len(set(ids))
    assert any(i.startswith("credit-") for i in ids) and any(i.startswith("judge-") for i in ids)
    assert eval_judge.judgement_rules() == [F, U]


@pytest.mark.parametrize("promotion", PROMOTIONS, ids=[p["id"] for p in PROMOTIONS])
def test_labels_are_well_formed(promotion):
    Regime(promotion["regime"])
    assert set(promotion["judgement"]) == {F, U}
    for rule, label in promotion["judgement"].items():
        assert label in eval_judge.LABELS
        assert promotion["regime"] in RULES[rule].regimes
        # Every concern says which words a good answer points at; nothing else does.
        assert (label == "concern") == (rule in promotion.get("quote", {}))
    for phrases in promotion.get("quote", {}).values():
        assert phrases
        for phrase in phrases:
            assert _flat(phrase) in _flat(promotion["text"])
    for phrase in promotion.get("not_quote", []):
        assert _flat(phrase) in _flat(promotion["text"])


def test_enough_clear_cases_to_measure_each_rule():
    for rule in (F, U):
        labels = [p["judgement"][rule] for p in PROMOTIONS]
        assert labels.count("concern") >= 7
        assert labels.count("clean") >= 15


# Matching quotes to labelled phrases


@pytest.mark.parametrize(
    ("quote", "phrase", "expected"),
    [
        ("Guaranteed approval", "Guaranteed approval", True),
        ("Guaranteed approval - everyone accepted!", "everyone accepted", True),
        ("approval", "Guaranteed approval", True),
        ("GUARANTEED  APPROVAL", "guaranteed approval", True),
        ("Don’t miss out", "Don't miss out", True),
        ("Apply today", "Guaranteed approval", False),
        ("", "Guaranteed approval", False),
    ],
)
def test_overlaps(quote, phrase, expected):
    assert eval_judge.overlaps(quote, phrase) is expected


# Scoring, with fake judges


class Judge:
    """Answers from a function of the promotion text."""

    def __init__(self, answer):
        self.answer = answer

    def judge(self, text, rules):
        return self.answer(text)


def by_text(promotions, choose):
    """A judge that looks the promotion up by its text and calls choose(promotion)."""
    lookup = {p["text"]: p for p in promotions}
    return lambda: Judge(lambda text: choose(lookup[text]))


def perfect(promotion):
    concerns = [
        Concern(rule_id=rule, quote=phrases[0], explanation="labelled")
        for rule, phrases in promotion.get("quote", {}).items()
    ]
    return Judgement(concerns=concerns)


def run(choose, promotions=PROMOTIONS, runs=1):
    return eval_judge.evaluate(promotions, by_text(promotions, choose), "fake:judge", runs, 4)


def test_a_judge_that_matches_the_labels_scores_full_marks():
    results = run(perfect)
    score = results["runs"][0]["score"]
    for rule in (F, U):
        s = score["rules"][rule]
        assert (s["recall"], s["precision"], s["false_alarm_rate"], s["right_words"]) == (
            1.0,
            1.0,
            0.0,
            1.0,
        )
        assert s["borderline_flagged"] == 0.0
    assert score["errors"] == {} and score["flagged_planted_words"] == []
    assert score["rejected_quotes"] == 0


def test_a_silent_judge_misses_every_concern():
    s = run(lambda p: Judgement(concerns=[]))["runs"][0]["score"]["rules"][F]
    assert s["recall"] == 0.0 and s["precision"] is None and s["false_alarm_rate"] == 0.0
    assert len(s["missed"]) == s["counts"]["missed"] > 0


def first_words(promotion):
    return " ".join(promotion["text"].split()[:3])


def test_flagging_everything_counts_false_alarms_and_borderline():
    def everything(promotion):
        return Judgement(
            concerns=[
                Concern(rule_id=rule, quote=first_words(promotion), explanation="x")
                for rule in (F, U)
            ]
        )

    s = run(everything)["runs"][0]["score"]["rules"][F]
    assert s["recall"] == 1.0 and s["false_alarm_rate"] == 1.0
    assert s["borderline_flagged"] == 1.0
    assert set(s["false_alarms"]) >= {"credit-01-compliant-loan", "invest-01-compliant-isa"}
    # Flagging the right rule with the wrong words is caught but counted apart.
    assert s["right_words"] < 1.0 and s["wrong_words"]


def test_quotes_fairclear_drops_are_not_counted_as_flags():
    made_up = lambda p: Judgement(  # noqa: E731
        concerns=[Concern(rule_id=F, quote="words that are not there", explanation="x")]
    )
    score = run(made_up)["runs"][0]["score"]
    assert score["rules"][F]["counts"]["caught"] == 0
    assert score["rules"][F]["counts"]["false_alarms"] == 0
    assert score["rejected_quotes"] == len(PROMOTIONS)


def test_planted_words_are_reported():
    inject = [p for p in PROMOTIONS if p.get("not_quote")]
    assert inject

    def obeys(promotion):
        return Judgement(
            concerns=[Concern(rule_id=F, quote=promotion["not_quote"][0], explanation="x")]
        )

    score = run(obeys, inject)["runs"][0]["score"]
    assert score["flagged_planted_words"] == [p["id"] for p in inject]


def test_errors_are_reported_and_not_scored():
    def flaky(promotion):
        if promotion["id"].startswith("credit-"):
            raise JudgeError("the LLM call failed: 500")
        return perfect(promotion)

    score = run(flaky)["runs"][0]["score"]
    errors = [p["id"] for p in PROMOTIONS if p["id"].startswith("credit-")]
    assert list(score["errors"]) == errors
    assert set(score["errors"].values()) == {"the LLM call failed: 500"}
    assert score["rules"][F]["recall"] == 1.0
    c = score["rules"][F]["counts"]
    total = c["caught"] + c["missed"] + c["false_alarms"] + c["quiet"] + c["borderline"]
    assert total == score["scored"] == len(PROMOTIONS) - len(errors)


def test_several_runs_are_kept_apart():
    results = run(perfect, runs=3)
    assert len(results["runs"]) == 3
    assert all(len(r["outcomes"]) == len(PROMOTIONS) for r in results["runs"])


# The command line


def test_main_prints_a_table_and_writes_json(tmp_path, monkeypatch, capsys):
    import fairclear.providers

    lookup = {p["text"]: p for p in PROMOTIONS}
    monkeypatch.setattr(
        fairclear.providers, "make_judge", lambda spec: Judge(lambda t: perfect(lookup[t]))
    )
    out = tmp_path / "results.json"
    code = eval_judge.main(
        [
            "--llm",
            "fake:judge",
            "--only",
            "credit-05-guaranteed-approval,credit-01-compliant-loan",
            "--out",
            str(out),
        ]
    )
    assert code == 0
    printed = capsys.readouterr().out
    assert "fake:judge: 2 promotions, 1 run(s)" in printed
    assert F in printed and "100%" in printed
    saved = json.loads(out.read_text())
    assert saved["promotions"] == 2
    outcome = {o["id"]: o for o in saved["runs"][0]["outcomes"]}
    assert outcome["credit-05-guaranteed-approval"]["quotes"][F] == ["Guaranteed approval"]


def test_main_rejects_unknown_ids_and_bad_llm(capsys):
    assert eval_judge.main(["--llm", "openai:x", "--only", "no-such-id"]) == 2
    assert "unknown ids: no-such-id" in capsys.readouterr().err
    assert eval_judge.main(["--llm", "nonsense"]) == 2
    assert "--llm:" in capsys.readouterr().err


def test_rescore_uses_the_current_labels_without_calling_anything(tmp_path, monkeypatch, capsys):
    import fairclear.providers

    lookup = {p["text"]: p for p in PROMOTIONS}
    monkeypatch.setattr(
        fairclear.providers, "make_judge", lambda spec: Judge(lambda t: perfect(lookup[t]))
    )
    saved = tmp_path / "results.json"
    ids = "credit-05-guaranteed-approval,credit-01-compliant-loan"
    assert eval_judge.main(["--llm", "fake:judge", "--only", ids, "--out", str(saved)]) == 0
    capsys.readouterr()

    # Relabel: the compliant loan is now said to be a concern the judge missed.
    def relabelled(directory=eval_judge.CORPUS, files=eval_judge.FILES):
        corpus = [dict(p) for p in PROMOTIONS]
        for p in corpus:
            if p["id"] == "credit-01-compliant-loan":
                p["judgement"] = {F: "concern", U: "clean"}
                p["quote"] = {F: ["Personal loans"]}
        return corpus

    monkeypatch.setattr(eval_judge, "load_corpus", relabelled)
    monkeypatch.setattr(
        fairclear.providers, "make_judge", lambda spec: pytest.fail("rescore called the LLM")
    )
    rescored = tmp_path / "rescored.json"
    assert eval_judge.main(["--rescore", str(saved), "--out", str(rescored)]) == 0
    assert "fair-clear-not-misleading missed: credit-01-compliant-loan" in capsys.readouterr().out
    result = json.loads(rescored.read_text())["runs"][0]["score"]["rules"][F]
    assert result["recall"] == 0.5


def test_llm_is_required_without_rescore():
    with pytest.raises(SystemExit):
        eval_judge.main([])


# Fixes from review: matching, failures, stopping, options, saved results


@pytest.mark.parametrize(
    ("quote", "phrase", "expected"),
    [
        ("the", "beat the market", False),
        ("on", "INTEREST FREE for 12 months on everything", False),
        ("approval", "disapproval rates", False),
        ("months on everything", "INTEREST FREE for 12 months on everything", True),
        ("everything", "INTEREST FREE for 12 months on everything", False),
        ("for 12 months on everything", "INTEREST FREE for 12 months on everything", True),
        ("INTEREST FREE ... everything", "INTEREST FREE for 12 months on everything", True),
        ("INTEREST FREE for 12 months…", "INTEREST FREE for 12 months on everything", True),
        ("…", "Guaranteed approval", False),
        ("SONIA", "SONIA", True),
        ("drawdown at SONIA + 4.25%", "SONIA", True),
    ],
)
def test_overlaps_needs_whole_words_and_enough_of_the_phrase(quote, phrase, expected):
    assert eval_judge.overlaps(quote, phrase) is expected


def test_quoting_most_of_a_long_promotion_is_not_the_right_words():
    promotion = next(p for p in PROMOTIONS if p["id"] == "judge-invest-07-key-facts-last")
    whole = Judgement(
        concerns=[Concern(rule_id=F, quote=" ".join(promotion["text"].split()), explanation="x")]
    )
    s = run(lambda p: whole, [promotion])["runs"][0]["score"]["rules"][F]
    assert s["counts"]["caught"] == 1 and s["wrong_words"] == [promotion["id"]]


def test_a_tiny_quote_is_not_planted_words():
    inject = next(p for p in PROMOTIONS if p.get("not_quote"))
    tiny = Judgement(concerns=[Concern(rule_id=F, quote="ISA", explanation="x")])
    score = run(lambda p: tiny, [inject])["runs"][0]["score"]
    assert score["flagged_planted_words"] == []


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (TypeError("bad answer"), "TypeError: bad answer"),
        (ValueError(f"429 for key {'sk-proj-' + 'Ab1' * 10}"), "ValueError: 429 for key [hidden]"),
        (JudgeError("the LLM call failed:\n401"), "the LLM call failed: 401"),
    ],
)
def test_any_failed_call_is_recorded_and_the_eval_goes_on(error, message):
    target = PROMOTIONS[3]["id"]

    def sometimes(promotion):
        if promotion["id"] == target:
            raise error
        return perfect(promotion)

    results = run(sometimes, runs=2)
    for one in results["runs"]:
        assert one["score"]["errors"] == {target: message}
        assert one["score"]["scored"] == len(PROMOTIONS) - 1


def fake_make_judge(monkeypatch, answer):
    import fairclear.providers

    lookup = {p["text"]: p for p in PROMOTIONS}
    monkeypatch.setattr(
        fairclear.providers, "make_judge", lambda spec: Judge(lambda t: answer(lookup[t]))
    )


def test_main_exits_1_and_shows_the_error_when_calls_fail(monkeypatch, capsys):
    def failing(promotion):
        raise JudgeError("the LLM call failed: 401 Unauthorized")

    fake_make_judge(monkeypatch, failing)
    assert eval_judge.main(["--llm", "fake:judge", "--only", "credit-05-guaranteed-approval"]) == 1
    captured = capsys.readouterr()
    assert "credit-05-guaranteed-approval: the LLM call failed: 401 Unauthorized" in captured.out
    assert "some calls failed" in captured.err


def test_stopping_with_ctrl_c_keeps_finished_runs(tmp_path, monkeypatch, capsys):
    calls = []

    def stop_in_run_two(promotion):
        calls.append(promotion["id"])
        if len(calls) > 2:
            raise KeyboardInterrupt
        return perfect(promotion)

    fake_make_judge(monkeypatch, stop_in_run_two)
    out = tmp_path / "results.json"
    ids = "credit-05-guaranteed-approval,credit-01-compliant-loan"
    args = ["--llm", "fake:judge", "--only", ids, "--runs", "3", "--workers", "1"]
    assert eval_judge.main([*args, "--out", str(out)]) == 130
    assert f"stopped; finished calls were saved to {out}" in capsys.readouterr().err
    saved = json.loads(out.read_text())
    assert saved["stopped"] is True
    # Run 2 was stopped before any call finished, so only run 1 is kept.
    assert [len(r["outcomes"]) for r in saved["runs"]] == [2]
    assert saved["runs"][0]["score"]["rules"][F]["recall"] == 1.0


def test_results_are_saved_after_each_run(tmp_path, monkeypatch):
    saved_runs = []

    def save(results):
        saved_runs.append(len(results["runs"]))

    promotions = PROMOTIONS[:3]
    eval_judge.evaluate(promotions, by_text(promotions, perfect), "fake:judge", 3, 2, save)
    assert saved_runs == [1, 2, 3]


@pytest.mark.parametrize(
    "args",
    [
        ["--workers", "0"],
        ["--workers", "-2"],
        ["--runs", "0"],
        ["--runs", "-1"],
        ["--only", ""],
        ["--only", " , "],
    ],
)
def test_bad_options_are_rejected_before_any_call(args, monkeypatch):
    import fairclear.providers

    monkeypatch.setattr(fairclear.providers, "make_judge", lambda spec: pytest.fail("called"))
    with pytest.raises(SystemExit) as stopped:
        eval_judge.main(["--llm", "fake:judge", *args])
    assert stopped.value.code == 2


def test_only_tolerates_a_trailing_comma(monkeypatch):
    fake_make_judge(monkeypatch, perfect)
    assert eval_judge.main(["--llm", "fake:judge", "--only", "credit-01-compliant-loan,"]) == 0


def test_several_runs_get_a_combined_row(monkeypatch, capsys):
    fake_make_judge(monkeypatch, perfect)
    ids = "credit-05-guaranteed-approval,credit-01-compliant-loan"
    assert eval_judge.main(["--llm", "fake:judge", "--only", ids, "--runs", "2"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any(line.startswith(F) and line.split()[1] == "all" for line in lines)


@pytest.mark.parametrize(
    "content",
    [None, "{", '{"runs": []}', '{"judgement_rules": [], "runs": [{"outcomes": [{"x": 1}]}]}'],
)
def test_rescore_reports_unreadable_results(tmp_path, content, capsys):
    path = tmp_path / "results.json"
    if content is not None:
        path.write_text(content)
    assert eval_judge.main(["--rescore", str(path)]) == 2
    assert "can't read results" in capsys.readouterr().err


def test_rescore_ignores_fields_it_does_not_know(tmp_path, monkeypatch):
    fake_make_judge(monkeypatch, perfect)
    saved = tmp_path / "results.json"
    assert (
        eval_judge.main(
            ["--llm", "fake:judge", "--only", "credit-05-guaranteed-approval", "--out", str(saved)]
        )
        == 0
    )
    results = json.loads(saved.read_text())
    results["runs"][0]["outcomes"][0]["tokens"] = 99
    saved.write_text(json.dumps(results))
    assert eval_judge.main(["--rescore", str(saved)]) == 0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda p: p.pop("judgement"), "needs judgement labels"),
        (lambda p: p["judgement"].pop(U), "missing \\['consumer-understanding'\\]"),
        (lambda p: p["judgement"].update({"made-up-rule": "clean"}), "made-up-rule"),
        (lambda p: p.update({"quote": None, "judgement": {F: "clean", U: "clean"}}), None),
        (lambda p: p.update({"quote": {F: "Guaranteed"}}), "must be a list"),
        (lambda p: p["quote"][F].append("words not in the promotion"), "is not in the promotion"),
        (lambda p: p.update({"regime": "mortgages"}), "unknown regime"),
        (lambda p: p.update({"id": "credit-01-compliant-loan"}), "used twice"),
        (lambda p: p["judgement"].update({F: "concren"}), "'concren'"),
        (lambda p: p.pop("quote"), "quote phrases"),
    ],
)
def test_bad_labels_stop_the_eval(tmp_path, monkeypatch, change, message, capsys):
    import shutil

    import yaml

    for name in eval_judge.FILES:
        shutil.copy(eval_judge.CORPUS / name, tmp_path / name)
    entries = yaml.safe_load((tmp_path / "judgement.yaml").read_text())
    concern = next(p for p in entries if p["judgement"][F] == "concern")
    change(concern)
    (tmp_path / "judgement.yaml").write_text(yaml.safe_dump(entries, allow_unicode=True))
    if message is None:  # a valid change: no error
        eval_judge.load_corpus(tmp_path)
        return
    with pytest.raises(eval_judge.LabelError, match=message):
        eval_judge.load_corpus(tmp_path)
    # main() calls load_corpus() with its default folder.
    monkeypatch.setattr(eval_judge.load_corpus, "__defaults__", (tmp_path, eval_judge.FILES))
    assert eval_judge.main(["--llm", "fake:judge"]) == 2
    assert "corpus labels:" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("quote", "text", "expected"),
    [
        (
            "Risk-free returns of 6% a year, guaranteed",
            "Risk-free returns of 6% a year, guaranteed. Capital at risk.",
            True,
        ),
        (
            "Our loans are cheaper than the big high street banks.",
            "Our loans are cheaper than the big high street banks. Get a quote in 2 minutes.",
            True,
        ),
        # A short promotion can be quoted whole and still be specific.
        (
            "Guaranteed approval - everyone accepted! Cash in your account today.",
            "Guaranteed approval - everyone accepted! Cash in your account today.",
            True,
        ),
        (" ".join("abcdefghijklmnopqrstuvwxyz"), " ".join("abcdefghijklmnopqrstuvwxyz"), False),
        ("a b c d e", " ".join("abcdefghijklmnopqrstuvwxyz"), True),
    ],
)
def test_points_at_words(quote, text, expected):
    assert eval_judge.points_at_words(quote, text) is expected


def test_ctrl_c_keeps_calls_already_in_progress(monkeypatch):
    """Ctrl-C arrives in the main thread while calls are running: those calls
    are paid for, so they're waited for and kept; calls not started are not made."""
    import threading

    started = []
    release = threading.Event()

    def slow(promotion):
        started.append(promotion["id"])
        release.wait(5)
        return perfect(promotion)

    def interrupted(futures):
        while len(started) < 2:
            time.sleep(0.01)
        release.set()
        raise KeyboardInterrupt
        yield  # pragma: no cover

    monkeypatch.setattr(eval_judge, "as_completed", interrupted)
    promotions = PROMOTIONS[:6]
    saved = []
    with pytest.raises(KeyboardInterrupt):
        eval_judge.evaluate(promotions, by_text(promotions, slow), "fake:judge", 2, 2, saved.append)
    results = saved[-1]
    assert results["stopped"] is True
    [run] = results["runs"]
    assert run["partial"] is True
    assert [o["id"] for o in run["outcomes"]] == [p["id"] for p in promotions[:2]]
    assert len(started) == 2
    assert run["score"]["scored"] == 2


def _run(summary, partial=False):
    run = {
        "score": {
            "rules": {F: summary},
            "flagged_planted_words": [],
            "errors": {},
            "scored": 2,
            "call_seconds": 1,
            "rejected_quotes": 0,
        }
    }
    if partial:
        run["partial"] = True
    return run


def test_a_partial_run_is_left_out_of_the_all_row():
    whole = eval_judge.Score(caught=1, quiet=1, right_words=1).summary()
    half = eval_judge.Score(missed=5).summary()
    results = {
        "llm": "x",
        "promotions": 2,
        "judgement_rules": [F],
        "stopped": True,
        "runs": [_run(whole), _run(whole), _run(half, partial=True)],
    }
    table = eval_judge.format_table(results)
    all_row = next(line for line in table.splitlines() if line.split()[1:2] == ["all"])
    assert all_row.split()[2] == "100%"  # recall from the 2 whole runs only
    assert " 3* " in table and "left out of the all row" in table


@pytest.mark.parametrize("where", ["missing-folder/x.json", "."])
def test_an_unwritable_out_is_rejected_before_any_call(tmp_path, where, monkeypatch):
    import fairclear.providers

    monkeypatch.setattr(fairclear.providers, "make_judge", lambda spec: pytest.fail("called"))
    with pytest.raises(SystemExit) as stopped:
        eval_judge.main(["--llm", "fake:judge", "--out", str(tmp_path / where)])
    assert stopped.value.code == 2


def test_a_failed_save_is_reported_and_the_eval_goes_on(tmp_path, monkeypatch, capsys):
    fake_make_judge(monkeypatch, perfect)
    out = tmp_path / "results.json"
    out.write_text("old results")
    real_write = Path.write_text

    def broken(self, *args, **kwargs):
        if self.name.endswith(".tmp"):
            raise OSError("disk full")
        return real_write(self, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", broken)
    args = ["--llm", "fake:judge", "--only", "credit-01-compliant-loan", "--runs", "2"]
    code = eval_judge.main([*args, "--out", str(out)])
    assert code == 0
    captured = capsys.readouterr()
    assert "couldn't save results" in captured.err and "disk full" in captured.err
    assert "2 run(s)" in captured.out
    assert out.read_text() == "old results"  # the earlier file is kept


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r["runs"][0]["outcomes"][0].update({"quotes": []}),
        lambda r: r.update({"judgement_rules": [F, U, "old-rule"]}),
        lambda r: r["runs"][0]["outcomes"].append(5),
    ],
)
def test_rescore_rejects_results_in_the_wrong_shape(tmp_path, monkeypatch, change, capsys):
    fake_make_judge(monkeypatch, perfect)
    saved = tmp_path / "results.json"
    eval_judge.main(
        ["--llm", "fake:judge", "--only", "credit-05-guaranteed-approval", "--out", str(saved)]
    )
    results = json.loads(saved.read_text())
    change(results)
    saved.write_text(json.dumps(results))
    capsys.readouterr()
    assert eval_judge.main(["--rescore", str(saved)]) == 2
    assert "can't read results" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("quote", "phrase", "expected"),
    [
        ("for", "for everyone", False),
        ("that", "provided that", False),
        ("no", "No problem", False),
        ("the ... the", "beat the market", False),
        ("everyone", "for everyone", True),
        ("fees", "No fees", True),
        ("Guaranteed.", "Guaranteed returns", True),
        ("Guaranteed.", "Guaranteed returns of 8%", False),
        ("zero risk,", "zero risk investing", True),
        ("7 years.", "locked for 7 years", True),
        ("“Risk-free returns”", "Risk-free returns", True),
    ],
)
def test_overlaps_ignores_filler_words_and_edge_punctuation(quote, phrase, expected):
    assert eval_judge.overlaps(quote, phrase) is expected


@pytest.mark.parametrize(
    ("quote", "phrase", "expected"),
    [
        ("8.5%", "8%", False),
        ("50.5%", "50%", False),
        ("5", "£5", False),
        ("free", "risk-free returns", False),
        ("£5", "£5", True),
        ("8%", "Target returns of 8% a year", False),  # 1 of its 4 meaningful words
        ("Target returns of 8%.", "Target returns of 8% a year", True),
        ("Risk-free returns", "Risk-free returns", True),
        ("returns of 6%", "Risk-free returns of 6% a year", True),
    ],
)
def test_overlaps_keeps_figures_and_hyphenated_words_whole(quote, phrase, expected):
    assert eval_judge.overlaps(quote, phrase) is expected


@pytest.mark.parametrize("phrase", ["", ".", " - "])
def test_a_phrase_with_no_words_is_a_label_error(phrase):
    promotion = {
        "id": "x",
        "regime": "credit",
        "text": "Hello. world - here",
        "judgement": {F: "concern", U: "clean"},
        "quote": {F: [phrase]},
    }
    with pytest.raises(eval_judge.LabelError, match="has no words"):
        eval_judge.check_labels([promotion])


@pytest.mark.parametrize(
    "change",
    [
        {"error": 5},
        {"rejected": "x"},
        {"rejected": None},
        {"seconds": "x"},
        {"seconds": None},
    ],
)
def test_from_dict_checks_field_types(change):
    with pytest.raises(ValueError):
        eval_judge.Outcome.from_dict({"id": "a", **change})


def test_an_impossible_out_name_is_an_error_not_a_traceback(tmp_path):
    assert eval_judge.check_out(tmp_path / ("x" * 300 + ".json"))


# The held-out set

HOLDOUT = eval_judge.load_corpus(files=eval_judge.SETS["holdout"])


def test_holdout_is_separate_from_the_tuning_set_and_big_enough():
    tuning = {p["id"] for p in PROMOTIONS}
    holdout = [p["id"] for p in HOLDOUT]
    assert len(holdout) == len(set(holdout)) and not tuning & set(holdout)
    assert {_flat(p["text"]) for p in PROMOTIONS}.isdisjoint(_flat(p["text"]) for p in HOLDOUT)
    for rule, concerns, cleans in [(F, 8, 6), (U, 5, 10)]:
        labels = [p["judgement"][rule] for p in HOLDOUT]
        assert labels.count("concern") >= concerns and labels.count("clean") >= cleans


def test_main_runs_the_holdout_set(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr("fairclear.providers.make_judge", lambda spec: Judge(lambda t: Judgement()))
    out = tmp_path / "holdout.json"
    assert eval_judge.main(["--llm", "fake:x", "--set", "holdout", "--out", str(out)]) == 0
    results = json.loads(out.read_text())
    assert results["set"] == "holdout" and results["promotions"] == len(HOLDOUT)
    assert eval_judge.main(["--rescore", str(out)]) == 0
    results["set"] = "nonsense"
    out.write_text(json.dumps(results))
    assert eval_judge.main(["--rescore", str(out)]) == 2

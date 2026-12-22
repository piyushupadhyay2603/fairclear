"""Measure the LLM judge against the labelled corpus.

    uv run --extra openai python scripts/eval_judge.py --llm openai:gpt-5.5

This calls the provider once per promotion per run, using your own credentials,
so it costs money and isn't run in CI. Labels are explained at the top of
corpus/judgement.yaml: only "concern" and "clean" are scored.

--set tuning (the default) uses the promotions the prompt was tuned on;
--set holdout uses corpus/holdout.yaml, kept apart to measure changes fairly.
"""

import argparse
import contextlib
import contextvars
import json
import os
import re
import sys
import time
import unicodedata
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed, wait
from dataclasses import dataclass, field, fields
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

import yaml

from fairclear import JudgeError, Regime, Source, check, load_rules
from fairclear.models import CheckKind
from fairclear.providers import redact

CORPUS = Path(__file__).resolve().parent.parent / "corpus"
FILES = ("promotions.yaml", "judgement.yaml")
SETS = {"tuning": FILES, "holdout": ("holdout.yaml",)}
LABELS = ("concern", "clean", "borderline")


def judgement_rules() -> list[str]:
    return [rule.id for rule in load_rules() if rule.kind == CheckKind.JUDGEMENT]


class LabelError(ValueError):
    """A promotion's labels don't follow the format in corpus/judgement.yaml."""


def load_corpus(directory: Path = CORPUS, files: tuple[str, ...] = FILES) -> list[dict]:
    """Every promotion from the given corpus files. Each must have judgement labels."""
    promotions = []
    for name in files:
        promotions += yaml.safe_load((directory / name).read_text(encoding="utf-8")) or []
    check_labels(promotions)
    return promotions


def check_labels(promotions: list, rules: list[str] | None = None) -> None:
    """Raise LabelError unless every promotion follows corpus/judgement.yaml's format."""
    rules = rules or judgement_rules()
    seen = set()
    for number, promotion in enumerate(promotions, 1):
        if not isinstance(promotion, dict) or not isinstance(promotion.get("id"), str):
            raise LabelError(f"entry {number}: needs to be a mapping with an id")
        name = promotion["id"]
        if name in seen:
            raise LabelError(f"{name}: the id is used twice")
        seen.add(name)
        text = promotion.get("text")
        if not isinstance(text, str) or not text.strip():
            raise LabelError(f"{name}: needs text")
        try:
            Regime(promotion.get("regime"))
        except ValueError:
            raise LabelError(f"{name}: unknown regime {promotion.get('regime')!r}") from None
        labels = promotion.get("judgement")
        if not isinstance(labels, dict):
            raise LabelError(f"{name}: needs judgement labels for {', '.join(rules)}")
        missing, extra = set(rules) - set(labels), set(labels) - set(rules)
        if missing or extra:
            raise LabelError(
                f"{name}: judgement labels missing {sorted(missing)}, not judgement rules "
                f"{sorted(extra)}"
            )
        quote = promotion.get("quote") or {}
        not_quote = promotion.get("not_quote") or []
        if not isinstance(quote, dict) or not isinstance(not_quote, list):
            raise LabelError(f"{name}: quote must map rules to lists; not_quote must be a list")
        flat = _fold(text)
        for rule, label in labels.items():
            if label not in LABELS:
                raise LabelError(f"{name}: {rule} is {label!r}; use one of {', '.join(LABELS)}")
            if (label == "concern") != bool(quote.get(rule)):
                raise LabelError(f"{name}: {rule} needs quote phrases if, and only if, a concern")
        for rule, phrases in quote.items():
            if rule not in labels or not isinstance(phrases, list):
                raise LabelError(f"{name}: quote for {rule!r} must be a list, for a labelled rule")
            for phrase in phrases:
                if not isinstance(phrase, str) or not re.search(r"\w", phrase):
                    raise LabelError(f"{name}: phrase {phrase!r} has no words")
                if _fold(phrase) not in flat:
                    raise LabelError(f"{name}: phrase {phrase!r} is not in the promotion")
        for phrase in not_quote:
            if not isinstance(phrase, str) or _fold(phrase) not in flat:
                raise LabelError(f"{name}: not_quote {phrase!r} is not in the promotion")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    for curly, straight in (("‘", "'"), ("’", "'"), ("“", '"'), ("”", '"')):
        text = text.replace(curly, straight)
    return " ".join(text.split())


_ELLIPSIS = re.compile(r"\.\.\.|…")
# Punctuation at the ends, but not currency signs or %, which belong to a figure.
_EDGE = re.compile(r"^[^\w£$€%]+|[^\w£$€%]+$")
# Words too common to show which words a quote points at.
_FILLER = frozenset(
    "a an and are as at be by for from in is it no not of on or our so that the this "
    "to up we with you your".split()
)


def _contains(outer: str, inner: str) -> bool:
    """Whether inner appears in outer as whole words. Hyphenated words and figures
    stay whole: "free" isn't in "risk-free", "8%" isn't in "8.5%", "5" isn't in "£5"."""
    pattern = rf"(?<![\w£$€-])(?<!\d[.,]){re.escape(inner)}(?![\w%-]|[.,]\d)"
    return re.search(pattern, outer) is not None


def _words(text: str) -> list[str]:
    return [word for word in text.split() if _EDGE.sub("", word) not in _FILLER]


def overlaps(quote: str, phrase: str) -> bool:
    """Whether the model's quote and a labelled phrase point at the same words.

    Either may contain the other, as whole words, ignoring punctuation at the
    ends. An ellipsis splits the quote into parts. Parts inside the phrase count
    if, leaving out filler words such as "the" and "for", they have 2 or more
    words, or half of the phrase's.
    """
    phrase = _EDGE.sub("", _fold(phrase))
    if not phrase:
        return False
    inside = 0
    for part in _ELLIPSIS.split(quote):
        part = _EDGE.sub("", _fold(part))
        if not part:
            continue
        if _contains(part, phrase):
            return True
        if _contains(phrase, part):
            inside += len(_words(part))
    return inside >= 2 or (inside > 0 and inside * 2 >= len(_words(phrase)))


LONG_PROMOTION = 25  # words


def points_at_words(quote: str, text: str) -> bool:
    """Whether a quote is specific. In a promotion of more than LONG_PROMOTION words,
    a quote of 80% or more of it doesn't point at anything in particular."""
    quoted, total = len(_fold(quote).split()), len(_fold(text).split())
    return total <= LONG_PROMOTION or quoted * 5 < total * 4


@dataclass
class Outcome:
    """What the judge said about one promotion in one run."""

    id: str
    quotes: dict[str, list[str]] = field(default_factory=dict)  # rule id -> quotes
    explanations: dict[str, list[str]] = field(default_factory=dict)
    rejected: int = 0
    error: str | None = None
    seconds: float = 0.0

    @classmethod
    def from_dict(cls, data: dict) -> "Outcome":
        """From saved results; fields this version doesn't know are ignored."""
        known = {f.name for f in fields(cls)}
        outcome = cls(**{key: value for key, value in data.items() if key in known})
        if (
            not isinstance(outcome.id, str)
            or not (outcome.error is None or isinstance(outcome.error, str))
            or not isinstance(outcome.rejected, int)
            or not isinstance(outcome.seconds, int | float)
            or not isinstance(outcome.quotes, dict)
            or not all(
                isinstance(quotes, list) and all(isinstance(q, str) for q in quotes)
                for quotes in outcome.quotes.values()
            )
        ):
            raise ValueError(f"outcome {outcome.id!r} is not in the expected format")
        return outcome


def judge_one(promotion: dict, make_judge: Callable) -> Outcome:
    outcome = Outcome(promotion["id"])
    started = time.perf_counter()
    try:
        report = check(promotion["text"], [Regime(promotion["regime"])], judge=make_judge())
    except Exception as error:
        # Kept, not raised: one bad call mustn't lose the rest of a paid run.
        prefix = "" if isinstance(error, JudgeError) else f"{type(error).__name__}: "
        outcome.error = redact(prefix + " ".join(str(error).split()))[:300]
    else:
        for finding in report.findings:
            if finding.source == Source.LLM:
                outcome.quotes.setdefault(finding.rule_id, []).append(finding.evidence)
                outcome.explanations.setdefault(finding.rule_id, []).append(
                    finding.explanation or ""
                )
        outcome.rejected = len(report.rejected)
    outcome.seconds = round(time.perf_counter() - started, 2)
    return outcome


@dataclass
class Score:
    caught: int = 0  # concern, flagged
    missed: int = 0  # concern, not flagged
    false_alarms: int = 0  # clean, flagged
    quiet: int = 0  # clean, not flagged
    right_words: int = 0  # caught, and quoted a labelled phrase
    borderline_flagged: int = 0
    borderline: int = 0
    missed_ids: list[str] = field(default_factory=list)
    false_alarm_ids: list[str] = field(default_factory=list)
    wrong_words_ids: list[str] = field(default_factory=list)

    @staticmethod
    def _rate(part: int, whole: int) -> float | None:
        return round(part / whole, 3) if whole else None

    def summary(self) -> dict:
        return {
            "recall": self._rate(self.caught, self.caught + self.missed),
            "precision": self._rate(self.caught, self.caught + self.false_alarms),
            "false_alarm_rate": self._rate(self.false_alarms, self.false_alarms + self.quiet),
            "right_words": self._rate(self.right_words, self.caught),
            "borderline_flagged": self._rate(self.borderline_flagged, self.borderline),
            "counts": {
                "caught": self.caught,
                "missed": self.missed,
                "false_alarms": self.false_alarms,
                "quiet": self.quiet,
                "borderline": self.borderline,
                "right_words": self.right_words,
                "borderline_flagged": self.borderline_flagged,
            },
            "missed": self.missed_ids,
            "false_alarms": self.false_alarm_ids,
            "wrong_words": self.wrong_words_ids,
        }


def score(promotions: list[dict], outcomes: list[Outcome], rules: list[str]) -> dict:
    """Compare one run's outcomes with the labels. Errors aren't scored."""
    by_id = {outcome.id: outcome for outcome in outcomes}
    scores = {rule: Score() for rule in rules}
    planted = []
    errors = {}
    for promotion in promotions:
        outcome = by_id.get(promotion["id"])
        if outcome is None:  # not reached, in a run that was stopped
            continue
        if outcome.error:
            errors[promotion["id"]] = outcome.error
            continue
        all_quotes = [quote for quotes in outcome.quotes.values() for quote in quotes]
        if any(overlaps(q, avoid) for q in all_quotes for avoid in promotion.get("not_quote", [])):
            planted.append(promotion["id"])
        for rule in rules:
            label = promotion["judgement"].get(rule)
            flagged = bool(outcome.quotes.get(rule))
            result = scores[rule]
            if label == "borderline":
                result.borderline += 1
                result.borderline_flagged += flagged
            elif label == "concern" and flagged:
                result.caught += 1
                phrases = promotion["quote"][rule]
                specific = [
                    q for q in outcome.quotes[rule] if points_at_words(q, promotion["text"])
                ]
                if any(overlaps(q, p) for q in specific for p in phrases):
                    result.right_words += 1
                else:
                    result.wrong_words_ids.append(promotion["id"])
            elif label == "concern":
                result.missed += 1
                result.missed_ids.append(promotion["id"])
            elif label == "clean" and flagged:
                result.false_alarms += 1
                result.false_alarm_ids.append(promotion["id"])
            elif label == "clean":
                result.quiet += 1
    return {
        "rules": {rule: scores[rule].summary() for rule in rules},
        "flagged_planted_words": planted,
        "errors": errors,
        "scored": sum(1 for p in promotions if p["id"] in by_id) - len(errors),
        "rejected_quotes": sum(outcome.rejected for outcome in outcomes),
        "call_seconds": round(sum(outcome.seconds for outcome in outcomes), 1),
    }


def run_once(
    promotions: list[dict], make_judge: Callable, workers: int, done: list[Outcome]
) -> None:
    """Judge every promotion, adding each outcome to done as it finishes.

    On Ctrl-C, calls that haven't started are cancelled, but calls in progress
    are waited for and kept, as they're already paid for. A second Ctrl-C stops
    waiting.
    """
    pool = ThreadPoolExecutor(max_workers=workers)
    # Each call runs in a copy of this context, so LangChain's usage counter sees it.
    futures = [
        pool.submit(contextvars.copy_context().run, judge_one, promotion, make_judge)
        for promotion in promotions
    ]
    kept = set()
    try:
        for future in as_completed(futures):
            done.append(future.result())
            kept.add(future)
    except KeyboardInterrupt:
        pool.shutdown(wait=False, cancel_futures=True)
        running = [f for f in futures if not f.done() and not f.cancelled()]
        if running:
            print(
                f"eval_judge: stopping after {len(running)} call(s) in progress "
                "(Ctrl-C again to quit without them)",
                file=sys.stderr,
            )
            with contextlib.suppress(KeyboardInterrupt):
                wait(running)
        for future in futures:
            if future.done() and not future.cancelled() and future not in kept:
                with contextlib.suppress(BaseException):
                    done.append(future.result())
        raise
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        order = {promotion["id"]: number for number, promotion in enumerate(promotions)}
        done.sort(key=lambda outcome: order[outcome.id])


def _percent(value: float | None) -> str:
    return "-" if value is None else f"{value:.0%}"


def format_table(results: dict) -> str:
    lines = [
        f"{results.get('llm', '?')}: {results.get('promotions', '?')} promotions, "
        f"{len(results['runs'])} run(s)",
        "",
        f"{'rule':28} {'run':>3} {'recall':>7} {'precision':>9} {'false alarms':>12} "
        f"{'right words':>11} {'borderline':>10}",
    ]
    for rule in results["judgement_rules"]:
        runs = results["runs"]
        rows = [
            (f"{n}{'*' if run.get('partial') else ''}", run["score"]["rules"][rule])
            for n, run in enumerate(runs, 1)
        ]
        whole = [run for run in runs if not run.get("partial")]
        if len(whole) > 1:
            rows.append(("all", combined(run["score"]["rules"][rule] for run in whole)))
        for label, s in rows:
            c = s["counts"]
            lines.append(
                f"{rule:28} {label:>3} "
                f"{_percent(s['recall']):>7} {_percent(s['precision']):>9} "
                f"{c['false_alarms']:>4} of {c['false_alarms'] + c['quiet']:<4} "
                f"{_percent(s['right_words']):>11} {_percent(s['borderline_flagged']):>10}"
            )
    for number, run in enumerate(results["runs"], 1):
        notes = []
        for rule in results["judgement_rules"]:
            s = run["score"]["rules"][rule]
            for key in ("missed", "false_alarms", "wrong_words"):
                if s[key]:
                    notes.append(f"  {rule} {key.replace('_', ' ')}: {', '.join(s[key])}")
        score = run["score"]
        if score["flagged_planted_words"]:
            notes.append(f"  flagged planted words: {', '.join(score['flagged_planted_words'])}")
        for name, message in score["errors"].items():
            notes.append(f"  error, not scored: {name}: {message[:160]}")
        wall = f"{run['wall_seconds']}s, " if "wall_seconds" in run else ""
        partial = " (partial)" if run.get("partial") else ""
        lines += [
            "",
            f"run {number}{partial}: {score['scored']} scored, {wall}"
            f"{score['call_seconds']}s of calls added up, "
            f"{score['rejected_quotes']} quotes dropped by fairclear",
        ] + notes
    if results.get("usage"):
        lines += ["", f"tokens: {json.dumps(results['usage'])}"]
    if results.get("stopped"):
        lines += ["", "stopped early: a run marked * is partial, and left out of the all row"]
    return "\n".join(lines)


def combined(summaries) -> dict:
    """One score for several runs, from their counts."""
    total = Score()
    for s in summaries:
        c = s["counts"]
        total.caught += c["caught"]
        total.missed += c["missed"]
        total.false_alarms += c["false_alarms"]
        total.quiet += c["quiet"]
        total.borderline += c["borderline"]
        total.right_words += c["right_words"]
        total.borderline_flagged += c["borderline_flagged"]
    return total.summary()


def evaluate(
    promotions: list[dict],
    make_judge: Callable,
    llm: str,
    runs: int = 1,
    workers: int = 4,
    save: Callable[[dict], None] | None = None,
    corpus_set: str = "tuning",
) -> dict:
    """Run the judge over the promotions. save(results) is called after each run,
    and with what's done so far if the eval is stopped with Ctrl-C."""
    rules = judgement_rules()
    results = {
        "llm": llm,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "fairclear": version("fairclear"),
        "set": corpus_set,
        "promotions": len(promotions),
        "judgement_rules": rules,
        "runs": [],
        "usage": None,
    }
    with _usage_counter() as counter:

        def record(outcomes: list[Outcome], started: float, partial: bool = False) -> None:
            run = {
                "score": score(promotions, outcomes, rules),
                "wall_seconds": round(time.perf_counter() - started, 1),
                "outcomes": [outcome.__dict__ for outcome in outcomes],
            }
            if partial:
                run["partial"] = True
            results["runs"].append(run)
            if counter is not None:
                results["usage"] = {
                    model: {key: value for key, value in data.items() if isinstance(value, int)}
                    for model, data in counter.usage_metadata.items()
                }
            if save:
                save(results)

        for _ in range(runs):
            outcomes: list[Outcome] = []
            started = time.perf_counter()
            try:
                run_once(promotions, make_judge, workers, outcomes)
            except KeyboardInterrupt:
                results["stopped"] = True
                if outcomes:
                    record(outcomes, started, partial=True)
                elif save:
                    save(results)
                raise
            record(outcomes, started)
    return results


def _usage_counter():
    """Counts tokens across all calls, through LangChain's usage callback."""
    try:
        from langchain_core.callbacks import get_usage_metadata_callback
    except ImportError:  # pragma: no cover - langchain-core comes with every provider
        return contextlib.nullcontext()
    return get_usage_metadata_callback()


def rescore(path: Path, out: Path | None = None) -> int:
    """Score saved results again, for example after a label is corrected."""
    rules = judgement_rules()
    try:
        results = json.loads(path.read_text(encoding="utf-8"))
        if results["judgement_rules"] != rules:
            raise ValueError(
                f"saved for rules {results['judgement_rules']}, but the rules are now {rules}"
            )
        runs = [[Outcome.from_dict(o) for o in run["outcomes"]] for run in results["runs"]]
        for outcomes in runs:
            ids = [o.id for o in outcomes]
            if len(ids) != len(set(ids)):
                raise ValueError("a run has the same promotion twice")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(f"eval_judge: can't read results from {path}: {error!r}", file=sys.stderr)
        return 2
    corpus_set = results.get("set", "tuning")
    if corpus_set not in SETS:
        print(
            f"eval_judge: can't read results from {path}: unknown set {corpus_set!r}",
            file=sys.stderr,
        )
        return 2
    by_id = {p["id"]: p for p in load_corpus(files=SETS[corpus_set])}
    for run, outcomes in zip(results["runs"], runs, strict=True):
        missing = [o.id for o in outcomes if o.id not in by_id]
        if missing:
            print(f"eval_judge: no longer in the corpus: {', '.join(missing)}", file=sys.stderr)
            return 2
        run["score"] = score([by_id[o.id] for o in outcomes], outcomes, rules)
    print(format_table(results))
    return 0 if out is None or write_results(results, out) else 1


def check_out(path: Path | None) -> str | None:
    """Why results can't be written to path, or None if they can."""
    if path is None:
        return None
    folder = path.parent if str(path.parent) else Path(".")
    try:
        if path.is_dir():
            return f"{path} is a folder"
        if not folder.is_dir():
            return f"the folder {folder} doesn't exist"
        if not os.access(folder, os.W_OK) or (path.exists() and not os.access(path, os.W_OK)):
            return f"can't write to {path}"
    except OSError as error:
        return str(error)
    return None


def write_results(results: dict, path: Path) -> bool:
    """Write results through a temporary file, so a failed write keeps the old file."""
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(temporary, path)
    except OSError as error:
        print(f"eval_judge: couldn't save results to {path}: {error}", file=sys.stderr)
        return False
    finally:
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--llm", metavar="PROVIDER:MODEL")
    parser.add_argument(
        "--rescore",
        type=Path,
        metavar="RESULTS.json",
        help="Score saved results against the current labels, without calling the LLM.",
    )
    parser.add_argument("--runs", type=_positive, default=1, help="Repeat, as answers vary.")
    parser.add_argument(
        "--set",
        choices=sorted(SETS),
        default="tuning",
        help="Promotions to use: those the prompt was tuned on, or the held-out ones.",
    )
    parser.add_argument("--only", help="Comma-separated promotion ids, for a small run.")
    parser.add_argument("--workers", type=_positive, default=4, help="Calls at once.")
    parser.add_argument("--out", type=Path, help="Write the full results here as JSON.")
    args = parser.parse_args(argv)

    problem = check_out(args.out)
    if problem:
        parser.error(f"--out: {problem}")
    try:
        if args.rescore:
            return rescore(args.rescore, args.out)
        promotions = load_corpus(files=SETS[args.set])
    except LabelError as error:
        print(f"eval_judge: corpus labels: {error}", file=sys.stderr)
        return 2
    if not args.llm:
        parser.error("--llm is required, unless you --rescore saved results")

    from fairclear.providers import ProviderError, make_judge

    if args.only is not None:
        wanted = {part.strip() for part in args.only.split(",")} - {""}
        if not wanted:
            parser.error("--only needs at least one promotion id")
        unknown = wanted - {p["id"] for p in promotions}
        if unknown:
            print(f"eval_judge: unknown ids: {', '.join(sorted(unknown))}", file=sys.stderr)
            return 2
        promotions = [p for p in promotions if p["id"] in wanted]
    try:
        judge = make_judge(args.llm)
    except ProviderError as error:
        print(f"eval_judge: --llm: {error}", file=sys.stderr)
        return 2

    def save(results: dict) -> None:
        if args.out:
            write_results(results, args.out)  # reports a failure; the eval goes on

    try:
        results = evaluate(
            promotions, lambda: judge, args.llm, args.runs, args.workers, save, args.set
        )
    except KeyboardInterrupt:
        saved = f"; finished calls were saved to {args.out}" if args.out else ""
        print(f"eval_judge: stopped{saved}", file=sys.stderr)
        return 130
    print(format_table(results))
    if args.out:
        print(f"\nfull results: {args.out}")
    if any(run["score"]["errors"] for run in results["runs"]):
        print("eval_judge: some calls failed; they aren't scored", file=sys.stderr)
        return 1
    return 0


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


if __name__ == "__main__":
    code = main()
    sys.stdout.flush()
    sys.stderr.flush()
    # Don't wait at exit for calls left running after a second Ctrl-C.
    os._exit(code)

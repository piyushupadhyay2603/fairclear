from importlib import resources

import yaml
from pydantic import TypeAdapter

from fairclear.detectors import get_detector, normalise
from fairclear.judge import Concern, Judge, Judgement, find_quote, quote_key
from fairclear.locate import locate, occurrence
from fairclear.models import (
    CheckKind,
    Finding,
    Regime,
    Rejection,
    RejectReason,
    Report,
    Rule,
    Severity,
    Source,
)

_RULES = TypeAdapter(list[Rule])


def load_rules() -> list[Rule]:
    rules: list[Rule] = []
    for path in sorted(resources.files("fairclear.rules").iterdir(), key=lambda p: p.name):
        if path.name.endswith((".yaml", ".yml")):
            rules.extend(_RULES.validate_python(yaml.safe_load(path.read_text(encoding="utf-8"))))
    ids = [rule.id for rule in rules]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"Duplicate rule ids: {sorted(duplicates)}")
    return rules


def check(
    text: str,
    regimes: Regime | str | list[Regime] | list[str],
    rules: list[Rule] | None = None,
    judge: Judge | None = None,
) -> Report:
    """Check a promotion. Judgement rules run only when a `judge` is given."""
    # A single Regime is a str, so set(regime) would be a set of its letters.
    if isinstance(regimes, str):
        regimes = [regimes]
    regimes = [Regime(r) for r in regimes]
    rules = load_rules() if rules is None else rules
    report = Report(findings=[])
    judgement_rules: list[Rule] = []
    normalised: str | None = None
    for rule in rules:
        if not set(rule.regimes) & set(regimes):
            continue
        if rule.kind == CheckKind.JUDGEMENT:
            if judge is None:
                report.skipped.append(rule.id)
            else:
                judgement_rules.append(rule)
            continue
        evidence = get_detector(rule.detector or rule.id)(text)
        if evidence is not None:
            matched = getattr(evidence, "matched", None)
            lines = None
            if matched:
                # Detectors match normalised text: find which occurrence of the words
                # they matched, then the same occurrence in the original.
                normalised = normalise(text) if normalised is None else normalised
                nth = occurrence(matched, normalised, evidence.start)
                lines = locate(matched, text, nth, whole_words=False)
            report.findings.append(
                Finding(
                    rule_id=rule.id,
                    title=rule.title,
                    severity=rule.severity,
                    message=rule.summary,
                    handbook_ref=rule.handbook_ref,
                    handbook_url=rule.handbook_url,
                    evidence=evidence,
                    matched=matched,
                    line=lines[0] if lines else None,
                    end_line=lines[1] if lines else None,
                    verified=rule.verified,
                )
            )
    if judgement_rules:
        _run_judge(judge, text, judgement_rules, report)
    return report


def _cut(value: object) -> str | None:
    return value[:200] if isinstance(value, str) else None


def _run_judge(judge: Judge, text: str, rules: list[Rule], report: Report) -> None:
    by_id = {rule.id: rule for rule in rules}
    report.judged = [rule.id for rule in rules]
    judgement = judge.judge(text, rules)
    if not isinstance(judgement, Judgement):
        raise TypeError(f"a judge must return a Judgement, not {type(judgement).__name__}")

    seen: set[tuple[str, str]] = set()
    seen_rejected: set[tuple[str, str, RejectReason]] = set()

    def reject(concern: Concern, reason: RejectReason) -> None:
        key = (concern.rule_id, quote_key(concern.quote), reason)
        if key not in seen_rejected:
            seen_rejected.add(key)
            report.rejected.append(
                Rejection(reason=reason, rule_id=_cut(concern.rule_id), quote=_cut(concern.quote))
            )

    for concern in judgement.concerns:
        rule = by_id.get(concern.rule_id)
        if rule is None:
            reject(concern, RejectReason.UNKNOWN_RULE)
            continue
        evidence = find_quote(concern.quote, text)
        if evidence is None:
            reject(concern, RejectReason.QUOTE_NOT_FOUND)
            continue
        key = (rule.id, quote_key(evidence))
        if key in seen:
            continue
        seen.add(key)
        lines = locate(evidence, text)
        report.findings.append(
            Finding(
                rule_id=rule.id,
                title=rule.title,
                # An LLM reading can flag a concern, but never fail the check on its own.
                severity=Severity.WARNING if rule.severity == Severity.BREACH else rule.severity,
                message=rule.summary,
                handbook_ref=rule.handbook_ref,
                handbook_url=rule.handbook_url,
                evidence=evidence,
                line=lines[0] if lines else None,
                end_line=lines[1] if lines else None,
                verified=rule.verified,
                source=Source.LLM,
                explanation=concern.explanation.strip() or None,
                suggested_rewrite=(concern.suggested_rewrite or "").strip() or None,
            )
        )
    report.rejected.extend(
        Rejection(reason=RejectReason.MALFORMED) for _ in range(judgement.malformed)
    )

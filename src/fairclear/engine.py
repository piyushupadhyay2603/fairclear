from importlib import resources

import yaml
from pydantic import TypeAdapter

from fairclear.detectors import get_detector
from fairclear.models import CheckKind, Finding, Regime, Report, Rule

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
    text: str, regimes: Regime | str | list[Regime] | list[str], rules: list[Rule] | None = None
) -> Report:
    # A single Regime is a str, so set(regime) would be a set of its letters.
    if isinstance(regimes, str):
        regimes = [regimes]
    regimes = [Regime(r) for r in regimes]
    rules = load_rules() if rules is None else rules
    report = Report(findings=[])
    for rule in rules:
        if not set(rule.regimes) & set(regimes):
            continue
        if rule.kind == CheckKind.JUDGEMENT:
            report.skipped.append(rule.id)
            continue
        evidence = get_detector(rule.detector or rule.id)(text)
        if evidence is not None:
            report.findings.append(
                Finding(
                    rule_id=rule.id,
                    title=rule.title,
                    severity=rule.severity,
                    message=rule.summary,
                    handbook_ref=rule.handbook_ref,
                    handbook_url=rule.handbook_url,
                    evidence=evidence,
                    verified=rule.verified,
                )
            )
    return report

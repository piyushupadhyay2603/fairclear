from enum import StrEnum

from pydantic import BaseModel, Field, HttpUrl


class Regime(StrEnum):
    """The kind of product a promotion is for. Rules apply to one or more regimes."""

    CREDIT = "credit"
    INVESTMENT = "investment"
    CRYPTO = "crypto"


class Severity(StrEnum):
    BREACH = "breach"
    WARNING = "warning"
    INFO = "info"


class CheckKind(StrEnum):
    DETECTOR = "detector"
    JUDGEMENT = "judgement"


class Rule(BaseModel):
    """One check in the rule pack.

    Rules cite the FCA Handbook by reference and link to it. They never contain
    Handbook text: `summary` is always our own wording.
    """

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    title: str
    handbook_ref: str
    handbook_url: HttpUrl
    regimes: list[Regime]
    severity: Severity
    kind: CheckKind
    detector: str | None = None
    summary: str
    verified: bool = False


class Finding(BaseModel):
    rule_id: str
    title: str
    severity: Severity
    message: str
    handbook_ref: str
    handbook_url: HttpUrl
    evidence: str | None = None
    verified: bool = Field(
        description="False when the rule's Handbook reference hasn't been checked by hand yet.",
    )


class Report(BaseModel):
    findings: list[Finding]
    skipped: list[str] = Field(
        default_factory=list,
        description="Rules that need an LLM judgement and were not run.",
    )

    @property
    def passed(self) -> bool:
        return not any(f.severity == Severity.BREACH for f in self.findings)

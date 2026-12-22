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


class Source(StrEnum):
    """What produced a finding: a pattern check, or an LLM reading the whole promotion."""

    DETECTOR = "detector"
    LLM = "llm"


class RejectReason(StrEnum):
    """Why an LLM finding was dropped."""

    QUOTE_NOT_FOUND = "quote_not_found"
    UNKNOWN_RULE = "unknown_rule"
    MALFORMED = "malformed"


class Rejection(BaseModel):
    """An LLM finding that was dropped. Text from the model is cut to 200 characters."""

    reason: RejectReason
    rule_id: str | None = None
    quote: str | None = None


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
    matched: str | None = Field(
        default=None,
        description="The exact words that triggered an automatic check. evidence quotes "
        "them with some context around them.",
    )
    line: int | None = Field(
        default=None,
        description="The line of the checked text where the finding's words start, from 1. "
        "None when they can't be placed.",
    )
    end_line: int | None = Field(
        default=None, description="The line where the finding's words end."
    )
    verified: bool = Field(
        description="False when the rule's Handbook reference hasn't been checked by hand yet.",
    )
    source: Source = Source.DETECTOR
    explanation: str | None = Field(
        default=None, description="For LLM findings: why the quoted words are a concern."
    )
    suggested_rewrite: str | None = Field(
        default=None, description="For LLM findings: an optional fairer wording."
    )


class Report(BaseModel):
    findings: list[Finding]
    skipped: list[str] = Field(
        default_factory=list,
        description="Rules that need an LLM judgement and were not run.",
    )
    judged: list[str] = Field(
        default_factory=list,
        description="Rules an LLM checked. Empty when no LLM was used.",
    )
    rejected: list[Rejection] = Field(
        default_factory=list,
        description=(
            "LLM findings that were dropped: the quoted words are not in the promotion, the "
            "rule is not one the LLM was asked about, or the finding was incomplete."
        ),
    )

    @property
    def passed(self) -> bool:
        return not any(f.severity == Severity.BREACH for f in self.findings)

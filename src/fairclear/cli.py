import re
import sys
from pathlib import Path
from typing import Annotated

import typer

from fairclear.engine import check as run_check
from fairclear.judge import CALL_FAILED, JudgeError
from fairclear.models import Regime, RejectReason, Source
from fairclear.providers import PROVIDERS, ProviderError, check_hint, make_judge, redact

EXIT_OK = 0
EXIT_BREACH = 1
EXIT_ERROR = 2

_REJECTED = {
    RejectReason.QUOTE_NOT_FOUND: "quoted words not in the promotion",
    RejectReason.UNKNOWN_RULE: "named a rule it wasn't asked about",
    RejectReason.MALFORMED: "were incomplete",
}
# Control characters, zero-width characters and text-direction overrides.
_HIDDEN = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff]")


def _plain(text: str) -> str:
    """Model text on one line, without hidden characters, so it can't send escape
    codes, reorder what's shown or print lines that look like findings."""
    return " ".join(_HIDDEN.sub("", text).split())


app = typer.Typer(help="Check UK financial promotions against FCA rules.", no_args_is_help=True)


@app.callback()
def main() -> None:
    """fairclear: a first-pass check, not legal advice."""


@app.command()
def check(
    path: Annotated[str, typer.Argument(help="File to check, or - for stdin.")],
    regime: Annotated[
        list[Regime], typer.Option("--regime", "-r", help="Product type. Repeat for several.")
    ],
    json_output: Annotated[bool, typer.Option("--json", help="Print the report as JSON.")] = False,
    llm: Annotated[
        str | None,
        typer.Option(
            "--llm",
            metavar="PROVIDER:MODEL",
            help=(
                "Also run the judgement rules through an LLM, for example openai:gpt-5.5. "
                "This sends the promotion to that provider, using your own credentials. "
                f"Providers: {', '.join(PROVIDERS)}."
            ),
        ),
    ] = None,
) -> None:
    judge = None
    if llm is not None:
        try:
            judge = make_judge(llm)
        except ProviderError as error:
            typer.echo(f"fairclear: --llm: {redact(_plain(str(error)))}", err=True)
            raise typer.Exit(code=EXIT_ERROR) from None
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        typer.echo(f"fairclear: can't read {path}: {error}", err=True)
        raise typer.Exit(code=EXIT_ERROR) from None
    llm_error = None
    try:
        report = run_check(text, regime, judge=judge)
    except JudgeError as error:
        # Still show what the automatic checks found.
        report = run_check(text, regime)
        llm_error = redact(_plain(str(error)))
        if llm_error.startswith(CALL_FAILED):
            # Usually the key, the model name or the network, not the answer.
            llm_error += f" ({check_hint(llm)})"

    if json_output:
        typer.echo(report.model_dump_json(indent=2))
    else:
        for finding in report.findings:
            ref = finding.handbook_ref
            if not finding.verified:
                ref += ", reference not yet verified"
            by_llm = " [LLM]" if finding.source == Source.LLM else ""
            typer.echo(f"[{finding.severity}]{by_llm} {finding.title} ({ref})")
            if finding.evidence:
                typer.echo(f'    "{finding.evidence}"')
            if finding.explanation:
                typer.echo(f"    {_plain(finding.explanation)}")
            else:
                typer.echo(f"    {finding.message}")
            if finding.suggested_rewrite:
                typer.echo(f'    Suggested: "{_plain(finding.suggested_rewrite)}"')
            typer.echo(f"    {finding.handbook_url}")
        if report.skipped:
            typer.echo(f"Not checked yet (needs an LLM): {', '.join(report.skipped)}")
        if report.judged:
            typer.echo(f"Checked by an LLM: {', '.join(report.judged)}")
        for reason, label in _REJECTED.items():
            count = sum(1 for r in report.rejected if r.reason == reason)
            if count:
                typer.echo(f"Ignored {count} LLM finding(s) that {label}.")
        if not report.findings:
            typer.echo("No problems found by the automatic checks.")

    if llm_error:
        typer.echo(
            f"fairclear: the LLM check failed, so only the automatic checks ran: {llm_error}",
            err=True,
        )
        raise typer.Exit(code=EXIT_ERROR)
    raise typer.Exit(code=EXIT_OK if report.passed else EXIT_BREACH)

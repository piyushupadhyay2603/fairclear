import sys
from pathlib import Path
from typing import Annotated

import typer

from fairclear.engine import check as run_check
from fairclear.models import Regime

EXIT_OK = 0
EXIT_BREACH = 1
EXIT_ERROR = 2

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
) -> None:
    try:
        text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        typer.echo(f"fairclear: can't read {path}: {error}", err=True)
        raise typer.Exit(code=EXIT_ERROR) from None
    report = run_check(text, regime)

    if json_output:
        typer.echo(report.model_dump_json(indent=2))
    else:
        for finding in report.findings:
            ref = finding.handbook_ref
            if not finding.verified:
                ref += ", reference not yet verified"
            typer.echo(f"[{finding.severity}] {finding.title} ({ref})")
            if finding.evidence:
                typer.echo(f'    "{finding.evidence}"')
            typer.echo(f"    {finding.message}")
            typer.echo(f"    {finding.handbook_url}")
        if report.skipped:
            typer.echo(f"Not checked yet (needs an LLM): {', '.join(report.skipped)}")
        if not report.findings:
            typer.echo("No problems found by the automatic checks.")

    raise typer.Exit(code=EXIT_OK if report.passed else EXIT_BREACH)

"""fairclear as an MCP server, so AI assistants such as Claude can check promotions.

Run `fairclear-mcp`, installed with `pip install "fairclear[mcp]"`. It talks MCP
over stdin and stdout, so an assistant's app starts it locally: nothing is hosted,
and the promotion text stays on the machine. Only the automatic checks run; the
judgement rules are listed as not checked, for the assistant to weigh itself.
"""

import shutil
import signal
import subprocess
import sys
from importlib.metadata import version
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field

from fairclear.engine import check, load_rules
from fairclear.models import CheckKind, Finding, Regime, Severity

# Far longer than any promotion; stops a runaway paste from tying the server up.
MAX_TEXT = 100_000

NOTE = (
    "A first-pass check by fairclear, not legal advice. Rules marked needs_judgement "
    "weren't checked: weigh them yourself or ask a human reviewer."
)

INSTRUCTIONS = """\
fairclear checks UK financial promotions (ads, emails, social posts, landing pages \
and app copy for credit, investments and crypto) against FCA rules. Use \
check_promotion when the user wants copy checked or asks whether it is compliant, \
and list_rules to see what fairclear covers. Its automatic checks look for \
specific wording, such as missing risk warnings or banned claims. Rules that need \
judgement, such as whether copy is fair, clear and not misleading, are not \
checked and are listed in not_checked. Results are a first pass, not legal advice: \
say so, and quote the evidence and the Handbook reference when you report a finding."""


def _regime_name(value: object) -> object:
    """Accept the spellings a model is likely to send: "Credit", " crypto", "investments".
    "all", "any" or nothing gives None, meaning every regime."""
    if not isinstance(value, str):
        return value
    name = value.strip().lower()
    if name in ("", "all", "any"):
        return None
    for regime in Regime:
        if name in (regime.value, regime.value + "s"):
            return regime.value
    raise ValueError(f"unknown regime {value!r}: use credit, investment or crypto")


def _regime_names(value: object) -> object:
    """One regime or several, as a list or a comma-separated string."""
    if isinstance(value, str):
        value = [value]
    if isinstance(value, list):
        # "credit, crypto" may come as one string, or inside a list.
        parts = [p for v in value for p in (v.split(",") if isinstance(v, str) else [v])]
        parts = [p for p in parts if not isinstance(p, str) or p.strip()]
        # "all" stands for every regime; checking more never hides a problem.
        if any(isinstance(p, str) and p.strip().lower() in ("all", "any") for p in parts):
            return [regime.value for regime in Regime]
        # Anything that isn't a string, None included, is left for validation to reject.
        return [_regime_name(p) if isinstance(p, str) else p for p in parts]
    return value


class CheckResult(BaseModel):
    """What check_promotion returns."""

    passed: bool = Field(description="False when any finding is a breach.")
    findings: list[Finding]
    not_checked: list[str] = Field(
        description="Rules for these regimes that need judgement and weren't checked."
    )
    note: str = NOTE


class RuleInfo(BaseModel):
    """One rule, as list_rules returns it."""

    id: str
    title: str
    regimes: list[Regime]
    severity: Severity
    needs_judgement: bool = Field(
        description="True for rules the automatic checks can't decide; check_promotion "
        "lists them as not checked."
    )
    summary: str
    handbook_ref: str
    handbook_url: str
    verified: bool = Field(description="Whether the Handbook reference was checked by hand.")


def check_promotion(
    text: Annotated[str, Field(description="The promotion's full text, as it would appear.")],
    regimes: Annotated[
        list[Regime],
        BeforeValidator(_regime_names),
        Field(
            description="The product types it promotes: credit, investment or crypto. "
            "Give every one that applies."
        ),
    ],
) -> CheckResult:
    """Check UK financial promotion copy against FCA rules: credit (loans, cards, BNPL,
    car finance), investment (ISAs, funds, pensions, shares) or crypto. Returns each
    problem found with its severity, the exact words in the promotion that caused it,
    and the FCA Handbook reference and link. Use it on draft or live copy whenever the
    user asks if a financial promotion is compliant or wants it reviewed."""
    from mcp.server.mcpserver.exceptions import ToolError

    if len(text) > MAX_TEXT:
        raise ToolError(f"text is {len(text):,} characters; the limit is {MAX_TEXT:,}")
    if not any(char.isalnum() for char in text):
        raise ToolError("text has no words in it: pass the promotion's full text")
    if not regimes:
        raise ToolError("regimes is empty: give at least one of credit, investment, crypto")
    report = check(text, list(dict.fromkeys(regimes)))
    return CheckResult(passed=report.passed, findings=report.findings, not_checked=report.skipped)


def list_rules(
    regime: Annotated[
        Regime | None,
        BeforeValidator(_regime_name),
        Field(description="Only rules for this product type. Leave out for all rules."),
    ] = None,
) -> list[RuleInfo]:
    """List the FCA rules fairclear checks, with what each one looks for and its
    Handbook reference. Use it to explain what fairclear covers, or to look up a rule
    id from check_promotion's results."""
    return [
        RuleInfo(
            id=rule.id,
            title=rule.title,
            regimes=rule.regimes,
            severity=rule.severity,
            needs_judgement=rule.kind == CheckKind.JUDGEMENT,
            summary=rule.summary,
            handbook_ref=rule.handbook_ref,
            handbook_url=str(rule.handbook_url),
            verified=rule.verified,
        )
        for rule in load_rules()
        if regime is None or regime in rule.regimes
    ]


def build_server():
    """The MCP server, with fairclear's tools. Needs the mcp extra."""
    from mcp.server import MCPServer
    from mcp.types import ToolAnnotations

    server = MCPServer(
        "fairclear",
        title="fairclear",
        instructions=INSTRUCTIONS,
        version=version("fairclear"),
        website_url="https://github.com/piyushupadhyay2603/fairclear",
        log_level="WARNING",
    )
    # Both tools only read: nothing is changed or sent anywhere.
    local_read = ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
    server.tool(title="Check a financial promotion", annotations=local_read)(check_promotion)
    server.tool(title="List fairclear's rules", annotations=local_read)(list_rules)
    return server


def _mcp_missing(error: ModuleNotFoundError) -> bool:
    return error.name == "mcp" or (error.name or "").startswith("mcp.")


def main() -> None:
    """Run the server over stdin and stdout, as MCP clients expect."""
    try:
        server = build_server()
    except ModuleNotFoundError as error:
        if not _mcp_missing(error):
            raise
        print('fairclear-mcp needs the MCP extra: pip install "fairclear[mcp]"', file=sys.stderr)
        sys.exit(2)
    try:
        server.run()
    except KeyboardInterrupt:  # Ctrl-C: stop quietly, with the usual exit status
        sys.exit(130)


def relaunch_command() -> list[str] | None:
    """The command that runs this version of the server with the MCP extra through
    uvx, or None when uvx isn't available."""
    uvx = shutil.which("uvx")
    if uvx is None:
        return None
    return [uvx, "--from", f"fairclear[mcp]=={version('fairclear')}", "fairclear-mcp"]


def _run_child(command: list[str]) -> int:
    """Run command sharing our stdin and stdout, passing on a stop signal, and return
    an exit status (128 + the signal number if a signal ended it)."""
    child = subprocess.Popen(command)

    def forward(signum, frame):
        child.send_signal(signum)

    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), forward)
    # Ctrl-C already reaches the child, which shares our terminal: just wait for it.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    code = child.wait()
    return 128 - code if code < 0 else code


def serve() -> None:
    """`fairclear mcp`: run the server. Without the MCP extra, run this same version
    with it through uvx, which is how MCP registries start fairclear (`uvx fairclear
    mcp`). Only the server writes to stdout; messages go to stderr."""
    try:
        import mcp  # noqa: F401
    except ModuleNotFoundError as error:
        if not _mcp_missing(error):
            raise
        command = relaunch_command()
        if command is None:
            print(
                'fairclear mcp needs the MCP extra: pip install "fairclear[mcp]", '
                'or run it with uvx: uvx --from "fairclear[mcp]" fairclear-mcp',
                file=sys.stderr,
            )
            sys.exit(2)
        print(f"fairclear: starting the MCP server with {command[2]} through uvx", file=sys.stderr)
        sys.stdout.flush()
        code = _run_child(command)
        if code not in (0, 130, 143):  # not a normal stop or Ctrl-C/SIGTERM
            print(
                f"fairclear: the MCP server stopped with exit code {code}. If {command[2]} "
                'isn\'t on PyPI (a development install), use: pip install "fairclear[mcp]"',
                file=sys.stderr,
            )
        sys.exit(code)
    main()

"""The MCP server, through the MCP SDK's own client, as an assistant's app uses it."""

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from mcp import Client, StdioServerParameters

from fairclear import check, load_rules
from fairclear.mcp_server import MAX_TEXT, NOTE, build_server, main

PROMOTIONS = yaml.safe_load(
    (Path(__file__).parent.parent / "corpus" / "promotions.yaml").read_text(encoding="utf-8")
)


def call(name, arguments, server=None):
    async def go():
        async with Client(server or build_server()) as client:
            return await client.call_tool(name, arguments)

    return asyncio.run(go())


def tools():
    async def go():
        async with Client(build_server()) as client:
            return {tool.name: tool for tool in (await client.list_tools()).tools}

    return asyncio.run(go())


def test_the_server_offers_two_read_only_tools_with_clear_descriptions():
    found = tools()
    assert set(found) == {"check_promotion", "list_rules"}
    for tool in found.values():
        assert tool.annotations.read_only_hint and not tool.annotations.destructive_hint
        assert not tool.annotations.open_world_hint
        assert len(tool.description) > 80 and tool.title
    schema = found["check_promotion"].input_schema
    assert set(schema["required"]) == {"text", "regimes"}
    assert schema["$defs"]["Regime"]["enum"] == ["credit", "investment", "crypto"]
    assert "regime" in found["list_rules"].input_schema["properties"]
    assert found["check_promotion"].output_schema["properties"]["findings"]


@pytest.mark.parametrize("promotion", PROMOTIONS, ids=[p["id"] for p in PROMOTIONS])
def test_check_promotion_gives_the_same_findings_as_the_library(promotion):
    result = call("check_promotion", {"text": promotion["text"], "regimes": [promotion["regime"]]})
    assert not result.is_error
    report = check(promotion["text"], promotion["regime"])
    got = result.structured_content
    assert got["passed"] == report.passed
    assert [f["rule_id"] for f in got["findings"]] == [f.rule_id for f in report.findings]
    assert [f["evidence"] for f in got["findings"]] == [f.evidence for f in report.findings]
    assert got["not_checked"] == report.skipped and got["note"] == NOTE
    # The text block carries the same result, for clients that don't read structured content.
    assert json.loads(result.content[0].text) == got


def test_a_finding_carries_what_an_assistant_needs_to_report_it():
    got = call(
        "check_promotion",
        {"text": "Guaranteed approval! Borrow £5,000 today.", "regimes": ["credit"]},
    ).structured_content
    assert got["passed"] is False
    finding = next(f for f in got["findings"] if f["rule_id"] == "guaranteed-credit")
    assert finding["severity"] == "breach"
    assert "Guaranteed approval" in finding["evidence"]
    assert finding["handbook_ref"] and finding["handbook_url"].startswith("https://")


@pytest.mark.parametrize(
    "regimes",
    [
        "credit",
        ["credit", "credit"],
        ["credit", "crypto"],
        "Credit",
        " CREDIT ",
        ["Credit", "crypto "],
        "credit, crypto",
        "credit,investments",
        ["credit, crypto"],
        "all",
        ["All"],
    ],
)
def test_regimes_can_be_one_or_several_in_the_spellings_models_use(regimes):
    got = call(
        "check_promotion", {"text": "Guaranteed approval for everyone!", "regimes": regimes}
    ).structured_content
    ids = [f["rule_id"] for f in got["findings"]]
    assert ids.count("guaranteed-credit") == 1


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({"text": "", "regimes": ["credit"]}, "no words"),
        ({"text": " \n\t", "regimes": ["credit"]}, "no words"),
        ({"text": "\u00a0\u200b\u200b", "regimes": ["credit"]}, "no words"),
        ({"text": "\x00", "regimes": ["credit"]}, "no words"),
        ({"text": "!!! £££", "regimes": ["credit"]}, "no words"),
        ({"text": "Loans", "regimes": []}, "regimes is empty"),
        ({"text": "Loans", "regimes": ","}, "regimes is empty"),
        ({"text": "x" * (MAX_TEXT + 1), "regimes": ["credit"]}, "the limit is"),
        ({"text": "Loans", "regimes": ["mortgage"]}, "unknown regime 'mortgage'"),
        ({"text": "Loans", "regimes": ["credit", "loan"]}, "unknown regime 'loan'"),
        ({"text": "Loans", "regimes": None}, "regimes"),
        ({"text": "Loans", "regimes": [None]}, "regimes"),
        ({"text": "Loans"}, "regimes"),
        ({"regimes": ["credit"]}, "text"),
        ({"text": 5, "regimes": ["credit"]}, "text"),
    ],
)
def test_bad_input_is_an_error_the_model_can_read(arguments, message):
    result = call("check_promotion", arguments)
    assert result.is_error
    assert message in result.content[0].text


def test_text_at_the_limit_is_checked():
    assert not call("check_promotion", {"text": "x" * MAX_TEXT, "regimes": "credit"}).is_error


@pytest.mark.parametrize("regime", [None, "credit", "investment", "crypto"])
def test_list_rules_matches_the_rule_pack(regime):
    arguments = {} if regime is None else {"regime": regime}
    result = call("list_rules", arguments)
    assert not result.is_error
    got = result.structured_content["result"]
    expected = [r for r in load_rules() if regime is None or regime in r.regimes]
    assert [r["id"] for r in got] == [r.id for r in expected]
    assert all(r["handbook_url"].startswith("https://") for r in got)
    judgement = {r["id"] for r in got if r["needs_judgement"]}
    assert judgement == {r.id for r in expected if r.kind == "judgement"}


def test_list_rules_rejects_an_unknown_regime():
    result = call("list_rules", {"regime": "mortgage"})
    assert result.is_error and "unknown regime 'mortgage'" in result.content[0].text


@pytest.mark.parametrize("regime", ["", "all", " Any "])
def test_list_rules_reads_all_or_nothing_as_every_rule(regime):
    got = call("list_rules", {"regime": regime}).structured_content["result"]
    assert len(got) == len(load_rules())


@pytest.mark.parametrize("regime", ["Crypto", " crypto ", "CRYPTO"])
def test_list_rules_accepts_the_spellings_models_use(regime):
    got = call("list_rules", {"regime": regime}).structured_content["result"]
    assert [r["id"] for r in got] == [r.id for r in load_rules() if "crypto" in r.regimes]


def test_the_regimes_schema_is_a_plain_list_of_known_values():
    schema = tools()["check_promotion"].input_schema
    regimes = schema["properties"]["regimes"]
    assert regimes["type"] == "array" and regimes["items"] == {"$ref": "#/$defs/Regime"}


def test_the_server_says_what_it_is_for():
    async def go():
        async with Client(build_server()) as client:
            return client.server_info, client.instructions

    info, instructions = asyncio.run(go())
    assert info.name == "fairclear" and info.version
    assert "check_promotion" in instructions and "not legal advice" in instructions


def test_fairclear_mcp_runs_over_stdio_as_a_real_client_starts_it():
    """Start the command the README tells people to configure, and talk to it."""
    script = Path(sys.executable).parent / "fairclear-mcp"
    assert script.exists()
    parameters = StdioServerParameters(command=str(script), env=dict(os.environ))

    async def go():
        async with Client(parameters) as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            result = await client.call_tool(
                "check_promotion", {"text": "Guaranteed approval!", "regimes": ["credit"]}
            )
            return names, result

    names, result = asyncio.run(go())
    assert names == {"check_promotion", "list_rules"}
    assert "guaranteed-credit" in [f["rule_id"] for f in result.structured_content["findings"]]


def test_without_the_extra_it_says_how_to_install_it(monkeypatch, capsys):
    real_import = __import__

    def no_mcp(name, *args, **kwargs):
        if name == "mcp" or name.startswith("mcp."):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", no_mcp)
    with pytest.raises(SystemExit) as stop:
        main()
    assert stop.value.code == 2
    assert 'pip install "fairclear[mcp]"' in capsys.readouterr().err


def test_the_command_is_installed_with_the_package():
    out = subprocess.run(
        [
            sys.executable,
            "-c",
            "from importlib.metadata import entry_points as e;"
            "print([x.value for x in e(group='console_scripts') if x.name=='fairclear-mcp'])",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "fairclear.mcp_server:main" in out


# ---- `fairclear mcp`, the command MCP registries start ----


def test_fairclear_mcp_command_serves_over_stdio():
    import sys
    from pathlib import Path

    # The fairclear command installed next to this Python, so PATH doesn't matter.
    folder = Path(sys.executable).parent
    fairclear = str(next(p for p in (folder / "fairclear", folder / "fairclear.exe") if p.exists()))

    async def go():
        async with Client(StdioServerParameters(command=fairclear, args=["mcp"])) as client:
            return {tool.name for tool in (await client.list_tools()).tools}

    assert asyncio.run(go()) == {"check_promotion", "list_rules"}


def _without_mcp(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def fake_import(name, *args, **kwargs):
        if name == "mcp" or name.startswith("mcp."):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", fake_import)


def test_without_the_mcp_extra_it_reruns_this_version_through_uvx(monkeypatch):
    from importlib.metadata import version

    from fairclear import mcp_server

    calls = []
    monkeypatch.setattr(mcp_server.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(mcp_server, "_run_child", lambda command: calls.append(command) or 0)
    _without_mcp(monkeypatch)
    with pytest.raises(SystemExit) as exit:
        mcp_server.serve()
    assert exit.value.code == 0
    assert calls == [
        ["/bin/uvx", "--from", f"fairclear[mcp]=={version('fairclear')}", "fairclear-mcp"]
    ]


def test_without_the_mcp_extra_or_uvx_it_explains_what_to_install(monkeypatch, capsys):
    from fairclear import mcp_server

    monkeypatch.setattr(mcp_server.shutil, "which", lambda name: None)
    _without_mcp(monkeypatch)
    with pytest.raises(SystemExit) as exit:
        mcp_server.serve()
    assert exit.value.code == 2
    assert 'pip install "fairclear[mcp]"' in capsys.readouterr().err


def test_relaunched_server_failure_is_explained_and_exit_code_kept(monkeypatch, capsys):
    from fairclear import mcp_server

    monkeypatch.setattr(mcp_server.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(mcp_server, "_run_child", lambda command: 1)
    _without_mcp(monkeypatch)
    with pytest.raises(SystemExit) as exit:
        mcp_server.serve()
    assert exit.value.code == 1
    err = capsys.readouterr()
    assert err.out == "" and 'pip install "fairclear[mcp]"' in err.err


def test_run_child_reports_a_signal_as_128_plus_its_number():
    import sys

    from fairclear import mcp_server

    if sys.platform == "win32":
        pytest.skip("POSIX signals")
    script = "import os, signal; os.kill(os.getpid(), signal.SIGTERM)"
    assert mcp_server._run_child([sys.executable, "-c", script]) == 143
    assert mcp_server._run_child([sys.executable, "-c", "raise SystemExit(3)"]) == 3

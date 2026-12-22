"""The Claude Desktop bundle: its manifest, its files, and that it starts and answers."""

import asyncio
import importlib.util
import json
import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("build_mcpb", ROOT / "scripts" / "build_mcpb.py")
build_mcpb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(build_mcpb)


@pytest.fixture(scope="module")
def bundle(tmp_path_factory):
    folder = tmp_path_factory.mktemp("bundle") / "mcpb"
    try:
        build_mcpb.stage(folder)
    except subprocess.CalledProcessError:
        # `uv lock` needs the package index, or a warm cache. CI always has it.
        if os.environ.get("CI"):
            raise
        pytest.skip("building the bundle needs network access to the package index")
    return folder


def test_manifest_describes_fairclear(bundle):
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert manifest["manifest_version"] == "0.4"
    assert manifest["name"] == "fairclear" and manifest["version"] == project["version"]
    assert manifest["server"]["type"] == "uv"
    assert (bundle / manifest["server"]["entry_point"]).is_file()
    assert "${__dirname}" in manifest["server"]["mcp_config"]["args"]
    assert manifest["compatibility"]["runtimes"]["python"] == project["requires-python"]
    assert "not legal advice" in manifest["long_description"]


def test_manifest_lists_the_servers_tools(bundle):
    manifest = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))
    assert [tool["name"] for tool in manifest["tools"]] == ["check_promotion", "list_rules"]
    assert all(tool["description"] for tool in manifest["tools"])


def test_bundle_is_fairclear_with_mcp_as_a_plain_dependency(bundle):
    pyproject = tomllib.loads((bundle / "pyproject.toml").read_text(encoding="utf-8"))
    deps = pyproject["project"]["dependencies"]
    names = [re.match(r"[A-Za-z0-9_.-]+", dep).group().lower() for dep in deps]
    assert pyproject["project"]["name"] == "fairclear"
    assert "mcp" in names and "pydantic" in names
    assert "optional-dependencies" not in pyproject["project"]
    assert (bundle / "uv.lock").is_file()
    assert (bundle / "src" / "fairclear" / "rules" / "core.yaml").is_file()
    assert not list(bundle.rglob("__pycache__"))


def _locked(path: Path) -> dict[str, str]:
    packages = tomllib.loads(path.read_text(encoding="utf-8"))["package"]
    return {package["name"]: package["version"] for package in packages}


def test_bundle_pins_the_versions_the_tests_ran_with(bundle):
    repo, shipped = _locked(ROOT / "uv.lock"), _locked(bundle / "uv.lock")
    assert "mcp" in shipped and "pydantic" in shipped
    same = {name for name in shipped if name in repo}
    assert {n: shipped[n] for n in same} == {n: repo[n] for n in same}
    assert set(shipped) <= set(repo)  # nothing new crept in


def test_bundle_starts_the_way_claude_desktop_runs_it_and_checks_copy(bundle):
    from mcp import Client, StdioServerParameters

    config = json.loads((bundle / "manifest.json").read_text(encoding="utf-8"))["server"]
    args = [arg.replace("${__dirname}", str(bundle)) for arg in config["mcp_config"]["args"]]

    async def go():
        params = StdioServerParameters(command=config["mcp_config"]["command"], args=args)
        async with Client(params) as client:
            tools = {tool.name for tool in (await client.list_tools()).tools}
            result = await client.call_tool(
                "check_promotion",
                {"text": "Intro.\n\nGuaranteed approval for everyone!", "regimes": ["credit"]},
            )
            return tools, result.structured_content

    tools, result = asyncio.run(asyncio.wait_for(go(), timeout=180))
    assert tools == {"check_promotion", "list_rules"}
    assert not result["passed"]
    assert [(f["rule_id"], f["line"]) for f in result["findings"]] == [("guaranteed-credit", 3)]

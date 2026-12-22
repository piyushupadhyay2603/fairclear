"""What a release publishes stays consistent: the version, the MCP Registry entry and
the README line the registry uses to check fairclear owns its PyPI package."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
SERVER = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))


def test_registry_entry_is_for_this_version():
    assert SERVER["version"] == VERSION
    assert [package["version"] for package in SERVER["packages"]] == [VERSION]
    assert SERVER["packages"][0]["identifier"] == "fairclear"
    assert SERVER["packages"][0]["registryType"] == "pypi"


def test_registry_entry_starts_the_mcp_server():
    package = SERVER["packages"][0]
    assert package["runtimeHint"] == "uvx" and package["transport"] == {"type": "stdio"}
    assert [arg["value"] for arg in package["packageArguments"]] == ["mcp"]


def test_registry_limits():
    assert 1 <= len(SERVER["description"]) <= 100
    assert re.fullmatch(r"[a-zA-Z0-9.-]+/[a-zA-Z0-9._-]+", SERVER["name"])


def test_readme_names_the_registry_entry_for_the_ownership_check():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    # The registry wants "mcp-name: <name>" followed by whitespace or the comment's end.
    assert re.search(rf"mcp-name: {re.escape(SERVER['name'])}(?=\s|-->)", readme)


def test_changelog_has_this_version():
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"\n## {VERSION}\n" in changelog

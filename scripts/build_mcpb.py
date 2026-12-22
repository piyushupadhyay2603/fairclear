"""Builds the Claude Desktop bundle (fairclear-<version>.mcpb): one file that installs
fairclear's MCP server in Claude Desktop with a double-click.

    uv run python scripts/build_mcpb.py             # writes dist/fairclear-<version>.mcpb
    uv run python scripts/build_mcpb.py --no-pack   # only the bundle folder, dist/mcpb/

The bundle uses the MCP Bundle "uv" server type (https://github.com/modelcontextprotocol/mcpb):
it holds fairclear's source, a pyproject.toml with the MCP SDK as a plain dependency, and a
uv.lock, and Claude Desktop installs Python and the locked dependencies itself. Packing
uses the official mcpb CLI through npx, so it needs Node.js.
"""

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MCPB_CLI = "@anthropic-ai/mcpb@2.1.2"
GITHUB = "https://github.com/piyushupadhyay2603/fairclear"
DOCS = "https://piyushupadhyay2603.github.io/fairclear/"

# Started by Claude Desktop with `uv run`, inside the bundle's own environment.
SERVER = '''\
"""Starts fairclear's MCP server. Claude Desktop runs this with `uv run`."""

from fairclear.mcp_server import main

main()
'''

IGNORE = """\
.venv/
__pycache__/
*.pyc
"""

LONG_DESCRIPTION = """\
fairclear checks UK financial promotions (ads, emails, social posts, landing pages and \
app copy for credit, investments and crypto) against FCA rules. Ask Claude whether some \
copy is OK to publish, and it runs fairclear's automatic checks: each finding names the \
rule, quotes the words that caused it and links to the FCA Handbook.

Everything runs on your computer: nothing is hosted, and fairclear sends the promotion \
text nowhere. Rules that need judgement, such as whether the copy is fair, clear and not \
misleading, are listed as not checked, for Claude or a person to weigh.

A first-pass check, not legal advice. Not affiliated with or endorsed by the FCA."""


def _toml_list(values: list[str]) -> str:
    return "[" + ", ".join(json.dumps(value) for value in values) + "]"


def bundle_pyproject(project: dict, build_system: dict) -> str:
    """fairclear's pyproject.toml for the bundle: the same package, with the MCP extra's
    packages as plain dependencies, so `uv run` installs everything without extras."""
    dependencies = [*project["dependencies"], *project["optional-dependencies"]["mcp"]]
    return "\n".join(
        [
            "# fairclear, packaged for the Claude Desktop bundle by scripts/build_mcpb.py.",
            "[project]",
            f"name = {json.dumps(project['name'])}",
            f"version = {json.dumps(project['version'])}",
            f"description = {json.dumps(project['description'])}",
            f"requires-python = {json.dumps(project['requires-python'])}",
            f"license = {json.dumps(project['license'])}",
            f"dependencies = {_toml_list(dependencies)}",
            "",
            "[build-system]",
            f"requires = {_toml_list(build_system['requires'])}",
            f"build-backend = {json.dumps(build_system['build-backend'])}",
            "",
        ]
    )


def tools() -> list[dict[str, str]]:
    """The MCP server's tools, as the manifest lists them."""
    from mcp import Client

    from fairclear.mcp_server import build_server

    async def go():
        async with Client(build_server()) as client:
            return (await client.list_tools()).tools

    return [{"name": tool.name, "description": tool.description} for tool in asyncio.run(go())]


def manifest(project: dict) -> dict:
    return {
        "manifest_version": "0.4",
        "name": "fairclear",
        "display_name": "fairclear",
        "version": project["version"],
        "description": "Check UK financial promotions against FCA rules before they go live.",
        "long_description": LONG_DESCRIPTION,
        "author": {"name": project["authors"][0]["name"], "url": GITHUB},
        "repository": {"type": "git", "url": f"{GITHUB}.git"},
        "homepage": DOCS,
        "documentation": f"{DOCS}mcp/",
        "support": f"{GITHUB}/issues",
        "license": project["license"],
        "keywords": project["keywords"],
        "server": {
            "type": "uv",
            "entry_point": "server.py",
            "mcp_config": {
                "command": "uv",
                # --frozen: install exactly what uv.lock pins, never re-resolve.
                "args": ["run", "--frozen", "--directory", "${__dirname}", "server.py"],
            },
        },
        "tools": tools(),
        "compatibility": {
            "platforms": ["darwin", "win32", "linux"],
            "runtimes": {"python": project["requires-python"]},
        },
    }


def stage(folder: Path) -> dict:
    """Write the bundle's files into folder, replacing what's there. Returns the manifest."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(
        ROOT / "src" / "fairclear",
        folder / "src" / "fairclear",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copy2(ROOT / "LICENSE", folder / "LICENSE")
    files = {
        "pyproject.toml": bundle_pyproject(project, pyproject["build-system"]),
        "server.py": SERVER,
        ".mcpbignore": IGNORE,
    }
    data = manifest(project)
    files["manifest.json"] = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    for name, content in files.items():
        (folder / name).write_text(content, encoding="utf-8", newline="\n")
    # Pin every dependency to the versions fairclear's own tests ran with: start from the
    # repository's uv.lock, which uv keeps wherever it still fits, so nothing is upgraded.
    shutil.copy2(ROOT / "uv.lock", folder / "uv.lock")
    subprocess.run(["uv", "lock", "--quiet", "--directory", str(folder)], check=True)
    return data


def pack(folder: Path, output: Path) -> None:
    npx = shutil.which("npx")
    if npx is None:
        sys.exit("packing needs Node.js (npx); use --no-pack to only build the folder")
    for command in (
        ["validate", str(folder / "manifest.json")],
        ["pack", str(folder), str(output)],
    ):
        subprocess.run([npx, "--yes", MCPB_CLI, *command], check=True)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--no-pack", action="store_true", help="only build the bundle folder")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "dist", help="default: dist/")
    args = parser.parse_args(argv)
    folder = args.out_dir / "mcpb"
    data = stage(folder)
    print(f"bundle folder: {folder}")
    if not args.no_pack:
        output = args.out_dir / f"fairclear-{data['version']}.mcpb"
        pack(folder, output)
        print(f"bundle: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

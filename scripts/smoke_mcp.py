"""Starts an MCP server command and checks fairclear's tools answer.

    uv run python scripts/smoke_mcp.py uvx fairclear@1.0.0 mcp

Used by the release workflow to check the published package starts the way MCP
Registry clients run it. Exits 0 if it works, 1 if not.
"""

import asyncio
import sys

from mcp import Client, StdioServerParameters


async def check(command: list[str]) -> None:
    async with Client(StdioServerParameters(command=command[0], args=command[1:])) as client:
        tools = {tool.name for tool in (await client.list_tools()).tools}
        assert tools == {"check_promotion", "list_rules"}, tools
        result = await client.call_tool(
            "check_promotion", {"text": "Guaranteed approval for everyone!", "regimes": ["credit"]}
        )
        rules = [finding["rule_id"] for finding in result.structured_content["findings"]]
        assert rules == ["guaranteed-credit"], rules


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    try:
        asyncio.run(asyncio.wait_for(check(argv), timeout=180))
    except Exception as error:  # report any failure as a failed check
        print(f"MCP smoke test failed: {error!r}", file=sys.stderr)
        return 1
    print("MCP smoke test passed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

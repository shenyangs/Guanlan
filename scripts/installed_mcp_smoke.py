#!/usr/bin/env python3
"""Open a real stdio MCP session against an isolated Guanlan installation."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

EXPECTED_FULL_TOOLS = {
    "guanlan_status",
    "guanlan_capabilities",
    "guanlan_agent",
    "guanlan_search",
    "guanlan_map",
    "guanlan_stock",
    "guanlan_route",
    "guanlan_workflow",
    "guanlan_page_diagnose",
    "guanlan_browser_assist_plan",
    "guanlan_browser_assist_run",
    "guanlan_recipe",
    "guanlan_read",
    "guanlan_open",
    "guanlan_find",
    "guanlan_click",
    "guanlan_literature",
    "guanlan_images",
    "guanlan_screenshot",
    "guanlan_research",
    "guanlan_investigate",
    "guanlan_compare",
    "guanlan_timeline",
    "guanlan_dossier",
    "guanlan_hotnews",
    "guanlan_pulse",
    "guanlan_feeds",
    "guanlan_daily",
    "guanlan_archive_search",
    "guanlan_archive_context",
    "guanlan_archive_verify",
    "guanlan_update",
}


async def smoke(command: Path) -> None:
    params = StdioServerParameters(command=str(command), args=["--profile", "full"])
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            initialized = await session.initialize()
            tools = await session.list_tools()

    assert initialized.serverInfo.name == "guanlan"
    assert initialized.serverInfo.version
    names = {tool.name for tool in tools.tools}
    assert names == EXPECTED_FULL_TOOLS, {
        "missing": sorted(EXPECTED_FULL_TOOLS - names),
        "extra": sorted(names - EXPECTED_FULL_TOOLS),
    }
    assert all(tool.inputSchema.get("type") == "object" for tool in tools.tools)
    update_tool = next(tool for tool in tools.tools if tool.name == "guanlan_update")
    assert update_tool.inputSchema["properties"]["action"]["enum"] == ["check", "install"]
    assert update_tool.annotations and update_tool.annotations.readOnlyHint is False
    print(f"installed MCP stdio smoke passed: server=guanlan tools={len(names)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", type=Path)
    args = parser.parse_args()
    if not args.command.is_file():
        raise SystemExit(f"MCP executable not found: {args.command}")
    asyncio.run(smoke(args.command.resolve()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

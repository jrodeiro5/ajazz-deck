"""Verify tool and skill discovery in memory, without a USB device."""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastmcp import Client
from fastmcp.skills import SkillsClientExtension

import mcp_server


async def check():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "buttons.yaml"
        path.write_text("layout: {columns: 6, rows: 4}\nbuttons: {24: {label: Last}}")
        with patch.object(mcp_server, "CONFIG_FILE", path):
            async with Client(
                mcp_server.mcp, extensions=[SkillsClientExtension()]
            ) as client:
                tools = {tool.name for tool in await client.list_tools()}
                assert len(tools) == 13
                assert {"get_layout", "get_button", "validate_config"} <= tools
                entries = await client.list_skills()
                assert len(entries) == 1
                skill = await client.read_skill(entries[0].uri)
                assert skill.name == "ajazz-deck"
                assert (await client.call_tool("get_layout", {})).data["keys"] == 24
                assert (await client.call_tool("validate_config", {})).data["valid"]
                assert (await client.call_tool("get_button", {"button_id": 24})).data[
                    "assignment"
                ]["label"] == "Last"


if __name__ == "__main__":
    asyncio.run(check())

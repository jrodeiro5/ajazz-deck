"""Verify MCP discovery, stdio and image errors without a device or network."""

import asyncio
import importlib
import os
import sys
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from uuid import uuid4

from fastmcp import Client
from fastmcp.client.transports.stdio import StdioTransport
from fastmcp.skills import SkillsClientExtension
from google.genai import types
from PIL import Image

import mcp_server


async def check(admin):
    with patch.dict(os.environ, {"AJAZZ_MCP_ADMIN": "1" if admin else "0"}):
        importlib.reload(mcp_server)
    with TemporaryDirectory() as folder:
        path = Path(folder) / "buttons.yaml"
        path.write_text("layout: {columns: 6, rows: 4}\nbuttons: {24: {label: Last}}")
        with patch.object(mcp_server, "CONFIG_FILE", path):
            async with Client(
                mcp_server.mcp, extensions=[SkillsClientExtension()]
            ) as client:
                tools = {tool.name for tool in await client.list_tools()}
                read_tools = {
                    "get_layout",
                    "get_button",
                    "validate_config",
                    "list_buttons",
                    "daemon_status",
                }
                if admin:
                    assert read_tools <= tools and len(tools) == 13
                else:
                    assert tools == read_tools
                entries = await client.list_skills()
                assert len(entries) == 1
                skill = await client.read_skill(entries[0].uri)
                assert skill.name == "ajazz-deck"
                assert (await client.call_tool("get_layout", {})).data["keys"] == 24
                assert (await client.call_tool("validate_config", {})).data["valid"]
                assert (await client.call_tool("get_button", {"button_id": 24})).data[
                    "assignment"
                ]["label"] == "Last"


async def check_stdio():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "buttons.yaml"
        path.write_text("buttons: {1: {label: Demo}}")
        transport = StdioTransport(
            command=sys.executable,
            args=[str(Path(mcp_server.__file__).resolve())],
            env={"AJAZZ_CONFIG": str(path), "AJAZZ_MCP_ADMIN": "0"},
            cwd=folder,
            keep_alive=False,  # Windows cannot delete the folder of a live process.
        )
        async with Client(transport) as client:
            validation = await client.call_tool("validate_config", {})
            assert validation.data["configured"] == 1
            result = await client.call_tool(
                "remove_button", {"button_id": 1}, raise_on_error=False
            )
            assert result.is_error
            assert path.read_text() == "buttons: {1: {label: Demo}}"


def check_image_response():
    import image_engine

    png = BytesIO()
    Image.new("RGBA", (4, 4), "red").save(png, "PNG")
    text = types.Part.from_text(text="not an image")
    image = types.Part.from_bytes(data=png.getvalue(), mime_type="image/png")
    with TemporaryDirectory() as folder:
        root = Path(folder)
        path = root / "buttons.yaml"
        path.write_text("buttons: {}")
        with (
            patch.object(mcp_server, "CONFIG_FILE", path),
            patch.object(mcp_server, "PID_FILE", root / "deck.pid"),
            patch.object(image_engine, "ICONS_DIR", root),
            patch.dict(os.environ, {"GOOGLE_API_KEY": uuid4().hex}),
            patch("google.genai.Client") as client,
        ):
            generate = client.return_value.models.generate_content
            text_only = types.Candidate(content=types.Content(parts=[text]))
            mixed = types.Candidate(content=types.Content(parts=[text, image]))
            for candidates in ([], [text_only]):
                generate.return_value = types.GenerateContentResponse(
                    candidates=candidates
                )
                result = mcp_server.set_button_image_from_prompt(1, "demo")
                assert "error" in result
                assert path.read_text() == "buttons: {}"
                assert not (root / "1.png").exists()

            generate.return_value = types.GenerateContentResponse(candidates=[mixed])
            result = mcp_server.set_button_image_from_prompt(1, "demo")
            assert result["status"] == "success"
            button = mcp_server._read_config()["buttons"][1]
            assert button["image"] == str(root / "1.png")
            with Image.open(root / "1.png") as icon:
                assert icon.size == (96, 96) and icon.mode == "RGB"


def check_image_error():
    with TemporaryDirectory() as folder:
        path = Path(folder) / "buttons.yaml"
        path.write_text("buttons: {}")
        with (
            patch.object(mcp_server, "CONFIG_FILE", path),
            patch("image_engine.process_image", side_effect=ValueError("private")),
        ):
            result = mcp_server.set_button_image_from_prompt(1, "demo")
            assert "error" in result and "private" not in result["error"]
            assert path.read_text() == "buttons: {}"


def check_profiles():
    from image_engine import PROJECT_DIR, icons_dir

    assert icons_dir(PROJECT_DIR / "buttons.yaml") == PROJECT_DIR / "icons"
    with TemporaryDirectory() as folder:
        path = Path(folder) / "buttons.yaml"
        other = Path(folder) / "other.yaml"
        assert len({icons_dir(path), icons_dir(other), PROJECT_DIR / "icons"}) == 3
        with (
            patch.object(mcp_server, "CONFIG_FILE", path),
            patch.object(mcp_server, "_daemon_running", return_value=(True, 1)),
            patch.object(mcp_server, "_run_cli") as run,
        ):
            for text, valid in (
                ("false", False),
                ("0", False),
                ("[]", False),
                ("", True),
            ):
                path.write_text(text)
                assert mcp_server.validate_config()["valid"] is valid, text
            path.write_text("layout: {columns: 6, rows: 4}")
            result = mcp_server.set_button(24, "Last", "noop")
            assert "not running" not in result and "Daemon unchanged" in result
            run.assert_not_called()


if __name__ == "__main__":
    asyncio.run(check(False))
    asyncio.run(check(True))
    asyncio.run(check_stdio())
    check_image_error()
    check_image_response()
    check_profiles()

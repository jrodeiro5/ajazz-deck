"""Offline smoke tests for the deck editor."""

import os
import subprocess
import sys
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

import yaml
from click.testing import CliRunner

import cli


def test_tui():
    runner = CliRunner()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "buttons.yaml"
        source = b"buttons:\n  1: {label: Alpha, command: original}\n"
        path.write_bytes(source)
        with patch.object(cli, "CONFIG_FILE", path):
            snapshot = runner.invoke(cli.cli, ["tui"])
            assert snapshot.exit_code == 0 and "Alpha" in snapshot.output
            assert "15" in snapshot.output and "original" not in snapshot.output
            with (
                patch.object(
                    cli.click, "prompt", side_effect=["Beta", "shell", "noop", "-"] * 2
                ),
                patch.object(cli.click, "confirm", side_effect=[False, True]),
                patch.object(cli.click, "pause"),
                patch.object(cli.subprocess, "run") as run,
            ):
                cli.edit_key(2)
                assert path.read_bytes() == source
                cli.edit_key(2)
                run.assert_not_called()
            buttons = yaml.safe_load(path.read_text())["buttons"]
            assert buttons[1]["label"] == "Alpha" and buttons[2]["command"] == "noop"
            assert next(path.parent.glob(".ajazz-backup-*")).read_bytes() == source
            path.write_text(
                "layout: {columns: 6, rows: 4}\nbuttons: {24: {label: Last}}"
            )
            assert "Last" in runner.invoke(cli.cli, ["tui"]).output
            assert runner.invoke(cli.cli, ["daemon", "start"]).exit_code == 1


def test_profile():
    with TemporaryDirectory() as folder:
        Path(folder, "deck.yaml").write_text("layout: {columns: 6, rows: 4}")
        for module in ("cli", "mcp_server"):
            code = f"import os, {module} as m; print(os.environ['AJAZZ_CONFIG'] == str(m.CONFIG_FILE), m.CONFIG_FILE)"
            result = subprocess.run(
                [sys.executable, "-c", code],
                cwd=folder,
                env={
                    **os.environ,
                    "AJAZZ_CONFIG": "deck.yaml",
                    "PYTHONPATH": str(cli.PROJECT_DIR),
                },
                capture_output=True,
                text=True,
                check=True,
            )
            assert result.stdout.split() == [
                "True",
                str(Path(folder, "deck.yaml").resolve()),
            ]
        with (
            patch.object(cli, "CONFIG_FILE", Path(folder, "deck.yaml")),
            patch.object(cli, "get_daemon_status", return_value="running (PID 1)"),
            patch.object(cli.subprocess, "run") as run,
        ):
            args = ["button", "set", "24", "--label", "Last", "--command", "noop"]
            output = CliRunner().invoke(cli.cli, args).output
            assert "offline only" in output and "not running" not in output
            run.assert_not_called()


def test_small_terminal():
    from config_models import AjazzConfig

    deck = AjazzConfig.model_validate({"layout": {"columns": 5, "rows": 8}})
    for selected in (1, 23, 40):
        out = StringIO()
        cli.Console(file=out, width=100).print(cli.deck_view(deck, selected, height=24))
        assert f"▶{selected:02}" in out.getvalue() and "Quit" in out.getvalue()
        assert len(out.getvalue().splitlines()) <= 24


def test_welcome():
    snapshot = CliRunner().invoke(cli.cli, [])
    assert snapshot.exit_code == 0 and "ajazz tui" in snapshot.output
    with (
        patch.object(cli, "console", cli.Console(file=StringIO())),
        patch.object(cli, "read_key", side_effect=[None, "q", "\r"]) as key,
    ):
        assert cli._show_welcome() is False
        with patch.dict(os.environ, {"NO_COLOR": "1"}):
            assert cli._show_welcome() is True
        key.assert_called_with(timeout=None)


def test_windows_keys():
    """Runs everywhere: the console module is a stand-in outside Windows."""
    msvcrt = Mock()
    msvcrt.getwch.side_effect = ["\xe0", "M", "\0", "H", "e", "\x04", "\x03"]
    with (
        patch.object(cli, "WINDOWS", True),
        patch.dict(sys.modules, {"msvcrt": msvcrt}),
    ):
        assert [cli.read_key() for _ in range(4)] == ["\x1b[C", "\x1b[A", "e", "q"]
        try:
            cli.read_key()
        except KeyboardInterrupt:
            pass
        else:
            raise AssertionError("Ctrl+C ignored")
        msvcrt.kbhit.return_value = False
        assert cli.read_key(timeout=0.01) is None


def test_queued_keys():
    import pty
    import termios

    master, slave = pty.openpty()
    try:
        initial = termios.tcgetattr(slave)
        os.write(master, b"\x1b[C\x1b[Bq")
        with patch.object(cli.sys, "stdin") as stdin:
            stdin.fileno.return_value = slave
            assert cli.read_key() == "\x1b[C"
            assert cli.read_key() == "\x1b[B"
            assert cli.read_key() == "q"
        restored = termios.tcgetattr(slave)
        # macOS sets PENDIN when returning to canonical mode with queued input.
        for attrs in (initial, restored):
            attrs[3] &= ~getattr(termios, "PENDIN", 0)
        assert restored == initial
    finally:
        os.close(slave)
        os.close(master)


if __name__ == "__main__":
    test_tui()
    test_windows_keys()
    if sys.platform != "win32":
        test_queued_keys()
    test_small_terminal()
    test_profile()
    test_welcome()

"""Offline smoke tests for the deck editor."""

import os
import pty
import termios
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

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


def test_queued_keys():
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
    test_queued_keys()
    test_small_terminal()
    test_welcome()

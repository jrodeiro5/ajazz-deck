#!/usr/bin/env python3
"""Simple AJAZZ CLI implementation."""

import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

import click
import yaml
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from paths import USER_DIR
from procs import alive

WINDOWS = sys.platform == "win32"

# Paths
PROJECT_DIR = Path(__file__).parent.resolve()
PID_FILE = USER_DIR / "deck.pid"
CONFIG_FILE = Path(os.getenv("AJAZZ_CONFIG", USER_DIR / "buttons.yaml")).resolve()
# Child processes run from PROJECT_DIR and must use this same profile.
os.environ["AJAZZ_CONFIG"] = str(CONFIG_FILE)
LOG_FILE = USER_DIR / "deck.log"

console = Console()

AJAZZ_BANNER = r"""
    _        _    _     _______  _______
   / \      | |  / \   |___   / |___   /
  / _ \  _  | | / _ \     /  /      /  /
 / ___ \| |_| |/ ___ \   /  /_     /  /_
/_/   \_\___//_/   \_\ /_____|   /_____|
 ____  _____  ____  _  __
|  _ \| ____||  __|| |/ /
| | | |  _|  | |   |  <
| |_| | |___ | |__ | . \
|____/|_____||____||_|\_\
"""
AJAZZ_RED = "#EA4C51"
AJAZZ_SUBTITLE = "Your macro pad. Controlled by AI."


def welcome_frame(logo, name, subtitle, accent, size, phase):
    """Render a centered wordmark with a single horizontal light sweep."""
    from rich.align import Align
    from rich.console import Group

    width, height = size
    lines = logo.strip("\n").splitlines()
    if height < len(lines) + 6 or width < max(map(len, lines)) + 2:
        lines = [name]
    beam = round((max(map(len, lines)) + 6) * phase) - 3
    art = Text(style=f"bold {accent}", no_wrap=True)
    for i, line in enumerate(lines):
        if i:
            art.append("\n")
        start = len(art)
        art.append(line)
        left, right = max(0, beam - 2), min(len(line), beam + 3)
        if left < right:
            art.stylize("bold white", start + left, start + right)
    hint = Text("Enter  Open deck     q  Quit", style="bold", no_wrap=True)
    if height < 4:
        return hint
    rows = [Align.center(art)]
    if height >= 6 and width >= len(subtitle):
        rows.extend([Text(""), Align.center(Text(subtitle))])
    rows.extend([Text(""), Align.center(hint)])
    return Align.center(Group(*rows), vertical="middle", height=height)


def _show_welcome():
    from rich.live import Live

    duration = 0 if "NO_COLOR" in os.environ else 0.85
    with Live(console=console, screen=True, auto_refresh=False) as live:
        start = time.monotonic()
        while True:
            phase = min(1, (time.monotonic() - start) / duration) if duration else 1
            frame = welcome_frame(
                AJAZZ_BANNER,
                "AJAZZ DECK",
                AJAZZ_SUBTITLE,
                AJAZZ_RED,
                console.size,
                phase,
            )
            live.update(frame, refresh=True)
            key = read_key(timeout=1 / 24 if phase < 1 else None)
            if key in ("q", "\x1b"):
                return False
            if key in ("\r", "\n"):
                return True


def read_config(*, as_model=False):
    """Read and parse buttons.yaml configuration."""
    from config_models import AjazzConfig

    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            config_data = yaml.safe_load(f)
            config = AjazzConfig(**config_data)
            if as_model:
                return config
            return {k: v.model_dump() for k, v in config.buttons.items()}
    except FileNotFoundError:
        console.print(
            f"[red]{CONFIG_FILE} not found.[/red] "
            "Add a button with [bold]ajazz button set[/bold]"
        )
        sys.exit(1)
    except yaml.YAMLError as e:
        console.print(f"[red]Error parsing YAML: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Configuration error: {e}[/red]")
        sys.exit(1)


def get_daemon_status():
    """Check if daemon is running via PID file."""
    if not PID_FILE.exists():
        return "stopped"

    try:
        pid = int(PID_FILE.read_text().strip())
    except (ValueError, FileNotFoundError):
        return "stopped"
    return f"running (PID {pid})" if alive(pid) else "stopped"


def spawn_daemon():
    """Start deck.py in the background and wait until it has written its PID."""
    proc = subprocess.Popen(
        [sys.executable, str(PROJECT_DIR / "deck.py")],
        cwd=PROJECT_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
        # Windows: survive the closing of this terminal.
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    for _ in range(100):
        if proc.poll() is not None:
            break
        if get_daemon_status() != "stopped":
            return PID_FILE.read_text().strip()
        time.sleep(0.1)
    raise RuntimeError(f"The daemon did not start. See {LOG_FILE}")


@click.group(invoke_without_command=True)
@click.pass_context
def cli(ctx):
    """AJAZZ AKP153 Macro Pad Controller"""
    if WINDOWS:  # Pipes default to a legacy code page there.
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    if ctx.invoked_subcommand is None:
        if not (sys.stdin.isatty() and console.is_terminal):
            console.print(Text(AJAZZ_BANNER, style=f"bold {AJAZZ_RED}"))
            console.print("AJAZZ DECK  /  ajazz tui  ·  ajazz --help")
        elif _show_welcome():
            ctx.invoke(tui)


def key_waiting(timeout):
    """Return whether a key arrives before the timeout."""
    if WINDOWS:
        import msvcrt

        end = time.monotonic() + timeout
        while not msvcrt.kbhit():
            if time.monotonic() >= end:
                return False
            time.sleep(0.005)
        return True
    import select

    return bool(select.select([sys.stdin], [], [], timeout)[0])


def read_key(timeout=None):
    """Read one terminal event without flushing keys typed during redraw."""
    if WINDOWS:
        import msvcrt

        if timeout is not None and not key_waiting(timeout):
            return None
        key = msvcrt.getwch()
        if key in ("\0", "\xe0"):  # Arrow keys arrive as two characters.
            arrows = {"H": "\x1b[A", "P": "\x1b[B", "M": "\x1b[C", "K": "\x1b[D"}
            return arrows.get(msvcrt.getwch(), "")
        if key == "\x03":
            raise KeyboardInterrupt
        return "q" if key in ("\x04", "\x1a") else key
    import select
    import termios
    import tty

    fd = sys.stdin.fileno()
    settings = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd, termios.TCSANOW)
        if timeout is not None and not select.select([fd], [], [], timeout)[0]:
            return None
        key = os.read(fd, 1)
        if key == b"\x1b":
            for _ in range(2):
                if not select.select([fd], [], [], 0.05)[0]:
                    break
                key += os.read(fd, 1)
        if key in (b"", b"\x04"):
            return "q"
        return key.decode("ascii", errors="ignore")
    finally:
        termios.tcsetattr(fd, termios.TCSANOW, settings)


def deck_view(deck, selected, accent=AJAZZ_RED, height=None):
    from rich import box
    from rich.console import Group

    layout = deck.layout
    grid = Table(
        box=box.ROUNDED,
        show_header=False,
        show_lines=True,
        expand=True,
        border_style="#40506a",
        padding=(0, 1),
    )
    for _ in range(layout.columns):
        grid.add_column(ratio=1, no_wrap=True)
    # Each row takes 3 lines; borders, title, detail and hint take 4.
    visible = max(1, min(layout.rows, (height - 4) // 3)) if height else layout.rows
    top = max(0, (selected - 1) // layout.columns + 1 - visible)
    for row in range(top, top + visible):
        start = row * layout.columns + 1
        cells = []
        for key in range(start, start + layout.columns):
            button = deck.buttons.get(key)
            label = (button.label or "Unlabeled") if button else "—"
            style = (
                f"bold {accent}"
                if key == selected
                else "#d7e3f4"
                if button
                else "#738298"
            )
            marker = "▶" if key == selected else " "
            cells.append(Text(f"{marker}{key:02}\n {label}", style=style))
        grid.add_row(*cells)
    current = deck.buttons.get(selected)
    title = Text(" AJAZZ  /  ", style=f"bold {AJAZZ_RED}")
    title.append(
        f"{layout.columns} × {layout.rows}     {len(deck.buttons)}/{layout.size} assigned",
        style="#b6c8df",
    )
    detail = Text(
        f" Key {selected} · ",
        style=f"bold {AJAZZ_RED}",
        no_wrap=True,
        overflow="ellipsis",
    )
    detail.append(
        (current.label or "Unlabeled") if current else "Unassigned", style="bold white"
    )
    if current:
        detail.append(
            f"   {current.type or 'shell'}   ·   Icon: {current.image or '—'}",
            style="#9db0ca",
        )
    return Group(
        title,
        grid,
        detail,
        Text(
            " Arrows / hjkl  Move    e  Edit    r  Reload    q  Quit", style="#a4b9d4"
        ),
    )


def native_view(executable, deck, selected, no_motion):
    """Exchange display data only; never send button commands to the renderer."""
    import json
    from tempfile import TemporaryDirectory

    tiles = []
    for key in range(1, deck.layout.size + 1):
        button = deck.buttons.get(key)
        if not button:
            tiles.append(None)
            continue
        label = button.label or "Unlabeled"
        detail = f"{label} · {button.type or 'shell'} · Icon: {button.image or '—'}"
        tiles.append([label, detail])
    with TemporaryDirectory() as folder:  # Windows locks a file that is still open.
        session = Path(folder) / "session.json"
        state = [deck.layout.columns, selected - 1, tiles, not no_motion]
        session.write_text(json.dumps(state))
        result = subprocess.run([executable, "--session", str(session)])
        if result.returncode:
            raise click.ClickException("Native display failed. Try ajazz tui --python.")
        action, key = session.read_text().split()
    if action not in ("e", "q", "r") or not 1 <= int(key) <= deck.layout.size:
        raise click.ClickException("Invalid response from the native display.")
    return action, int(key)


@cli.command()
@click.option(
    "--python", "python_only", is_flag=True, help="Use the portable Rich renderer."
)
@click.option("--no-motion", is_flag=True, help="Disable the focus transition.")
def tui(no_motion, python_only):
    """Browse and edit the grid without running button commands."""
    import shutil

    from rich.live import Live

    deck = read_config(as_model=True)
    selected = 1
    if not (sys.stdin.isatty() and console.is_terminal):
        console.print(deck_view(deck, selected))
        return
    native = None if python_only else shutil.which("ajazz-tui")
    while native:
        action, selected = native_view(native, deck, selected, no_motion)
        if action == "q":
            return
        if action == "e":
            edit_key(selected)
        deck = read_config(as_model=True)
        selected = min(selected, deck.layout.size)
    while True:
        cols = deck.layout.columns
        moves = {
            "\x1b[A": -cols,
            "\x1b[B": cols,
            "\x1b[C": 1,
            "\x1b[D": -1,
            "k": -cols,
            "j": cols,
            "l": 1,
            "h": -1,
        }
        with Live(
            deck_view(deck, selected, height=console.height),
            console=console,
            screen=True,
            auto_refresh=False,
        ) as live:
            while True:
                char = read_key()
                if char == "q":
                    return
                if char in ("e", "r"):
                    break
                step = moves.get(char, 0)
                dest = selected + step
                if not step or not 1 <= dest <= deck.layout.size:
                    continue
                if (
                    char in ("h", "l", "\x1b[C", "\x1b[D")
                    and (dest - 1) // cols != (selected - 1) // cols
                ):
                    continue
                selected = dest
                if not no_motion and "NO_COLOR" not in os.environ:
                    for color in ("#ffffff", "#ffb6b8"):
                        live.update(
                            deck_view(deck, selected, color, console.height),
                            refresh=True,
                        )
                        if key_waiting(0.035):
                            break
                live.update(
                    deck_view(deck, selected, height=console.height), refresh=True
                )
        if char == "e":
            edit_key(selected)
        deck = read_config(as_model=True)
        selected = min(selected, deck.layout.size)


def configured_layout():
    from config_models import DeckLayout

    if not CONFIG_FILE.exists():
        return DeckLayout()
    try:
        raw = yaml.safe_load(CONFIG_FILE.read_bytes()) or {}
        return DeckLayout.model_validate(raw.get("layout", {}))
    except (OSError, ValueError, AttributeError, yaml.YAMLError) as exc:
        raise click.ClickException("Cannot read the deck layout") from exc


def check_key(button_id):
    size = configured_layout().size
    if not 1 <= button_id <= size:
        raise click.ClickException(f"Button must be between 1 and {size}")


OFFLINE = "Custom layouts are offline only. Daemon unchanged."


def supports_driver():
    return configured_layout().has_driver


def edit_key(key):
    """Edit a single assignment, retaining unknown fields and a recoverable original."""
    from tempfile import NamedTemporaryFile

    from config_models import AjazzConfig

    path = CONFIG_FILE.resolve()
    original = path.read_bytes()
    config = yaml.safe_load(original)
    buttons = config.setdefault("buttons", {})
    slot = str(key) if str(key) in buttons else key
    entry = dict(buttons.get(slot, {}))
    if entry.get("script") and entry.get("command"):
        raise click.ClickException(
            "Both script and command are set. Edit this key in YAML."
        )
    entry["label"] = click.prompt("Label", default=entry.get("label") or None)
    kind = click.prompt(
        "Type",
        type=click.Choice(["shell", "script", "clipboard"]),
        default=entry.get("type") or "shell",
    )
    old = entry.pop("script", None) or entry.pop("command", None)
    entry["type"] = kind
    entry["command" if kind == "shell" else "script"] = click.prompt(
        "Command", default=old or None, show_default=False
    )
    icon = click.prompt("Icon path (- for none)", default=entry.get("image") or "-")
    if icon == "-":
        entry.pop("image", None)
    else:
        entry["image"] = icon
    buttons[slot] = entry
    updated = yaml.safe_dump(config, sort_keys=False, allow_unicode=True)
    try:
        AjazzConfig.model_validate(yaml.safe_load(updated))
    except ValueError as exc:
        raise click.ClickException(
            "Invalid button configuration. Check for duplicate labels."
        ) from exc
    if not click.confirm(
        f"Save key {key}? YAML formatting will change. A backup will be kept."
    ):
        return
    if path.read_bytes() != original:
        raise click.ClickException(
            "Config changed during editing. Reload before saving."
        )
    with NamedTemporaryFile(
        dir=path.parent, prefix=".ajazz-backup-", delete=False
    ) as backup:
        backup.write(original)
    with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(updated.encode())
    Path(tmp.name).replace(path)
    hint = "Restart the daemon to apply." if supports_driver() else OFFLINE
    click.pause(f"Saved. Backup: {backup.name}. {hint}")


@cli.command()
@click.argument("action", type=click.Choice(["start", "stop", "restart", "status"]))
def daemon(action):
    """Control AJAZZ daemon (start|stop|restart|status)."""

    if action == "status":
        status = get_daemon_status()
        console.print(f"Daemon status: [green]{status}[/green]")
        return

    if action in ("start", "restart") and not supports_driver():
        raise click.ClickException("Custom layouts are offline only.")
    if action == "start":
        try:
            if get_daemon_status() != "stopped":
                console.print("[yellow]Daemon already running[/yellow]")
                return
            console.print(f"[green]Daemon started (PID {spawn_daemon()})[/green]")
        except Exception as e:
            console.print(f"[red]Failed to start: {e}[/red]")
            sys.exit(1)

    elif action == "stop":
        if not PID_FILE.exists():
            console.print("[yellow]Daemon not running[/yellow]")
            return
        try:
            pid = int(PID_FILE.read_text().strip())
            os.kill(pid, 15)  # SIGTERM
            PID_FILE.unlink(missing_ok=True)
            console.print("[green]Daemon stopped[/green]")
        except (OSError, ValueError):
            console.print("[yellow]Daemon not running[/yellow]")
            PID_FILE.unlink(missing_ok=True)

    elif action == "restart":
        # Stop if running
        old_pid = None
        if PID_FILE.exists():
            try:
                old_pid = int(PID_FILE.read_text().strip())
                os.kill(old_pid, 15)
                # Don't unlink PID_FILE here; let the old process clean it up via atexit
            except (OSError, ValueError):
                # Old process already gone, clean up the stale file
                PID_FILE.unlink(missing_ok=True)

        # Wait for old process to fully terminate before starting new one
        # Check if the process is actually gone
        if old_pid:
            for _ in range(30):  # Wait up to 3 seconds
                if not alive(old_pid):
                    break  # Process is gone
                time.sleep(0.1)

        # Ensure PID file is gone before starting new daemon
        time.sleep(0.2)
        PID_FILE.unlink(missing_ok=True)

        # Start
        try:
            console.print(f"[green]Daemon restarted (PID {spawn_daemon()})[/green]")
        except Exception as e:
            console.print(f"[red]Failed to restart: {e}[/red]")
            sys.exit(1)


@cli.group()
def button():
    """Button management commands."""
    pass


@button.command()
@click.option("--json", "json_output", is_flag=True, help="Output in JSON format")
def list(json_output):
    """List all configured buttons."""
    buttons = read_config()

    if json_output:
        import json

        console.print(json.dumps(buttons, indent=2))
        return

    if not buttons:
        console.print("[yellow]No buttons configured[/yellow]")
        return

    table = Table(title="Configured Buttons")
    table.add_column("ID", style="cyan")
    table.add_column("Label", style="green")
    table.add_column("Type", style="magenta")
    table.add_column("Command", style="blue")

    for button_id, config in buttons.items():
        label = config.get("label", f"Button {button_id}")
        button_type = config.get("type", "shell")
        command = config.get("command") or config.get("script", "")
        command_preview = command[:50] + "..." if len(command) > 50 else command

        table.add_row(str(button_id), label, button_type, command_preview)

    console.print(table)


@button.command()
@click.argument("button_id", type=int)
def show(button_id):
    """Show specific button configuration."""
    buttons = read_config()

    if button_id not in buttons:
        console.print(f"[red]Button {button_id} not found[/red]")
        sys.exit(1)

    config = buttons[button_id]
    console.print(f"[cyan]Button {button_id} Configuration:[/cyan]")
    console.print(f"  Label: [green]{config.get('label', 'N/A')}[/green]")
    console.print(f"  Type: [magenta]{config.get('type', 'shell')}[/magenta]")

    command = config.get("command") or config.get("script", "")
    if command:
        console.print(f"  Command: [blue]{command}[/blue]")


@button.command()
@click.argument("button_id", type=int)
def test(button_id):
    """Test button command execution."""
    buttons = read_config()

    if button_id not in buttons:
        console.print(f"[red]Button {button_id} not found[/red]")
        sys.exit(1)

    config = buttons[button_id]
    command = config.get("command") or config.get("script", "")

    if not command:
        console.print(f"[red]Button {button_id} has no command configured[/red]")
        sys.exit(1)

    console.print(f"[cyan]Testing button {button_id}...[/cyan]")
    console.print(f"Command: [blue]{command[:100]}[/blue]")

    try:
        if config.get("type") in ("script", "clipboard"):
            subprocess.run(
                command,
                shell=True,
                timeout=10,
                capture_output=True,
            )
        else:
            subprocess.run(
                command if WINDOWS else shlex.split(command),
                timeout=5,
                capture_output=True,
            )
        console.print(f"[green]✓ Button {button_id} executed successfully[/green]")
    except subprocess.TimeoutExpired:
        console.print(f"[red]✗ Button {button_id} timed out[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]✗ Button {button_id} failed: {e}[/red]")
        sys.exit(1)


@button.command()
@click.argument("button_id", type=int)
@click.option("--label", required=True, help="Display label for the button")
@click.option("--command", required=True, help="Shell command to execute")
@click.option(
    "--type",
    "button_type",
    type=click.Choice(["shell", "clipboard", "script"]),
    default="shell",
    help="Execution mode (default: shell)",
)
@click.option("--icon", help="Optional path to .png icon file")
def set(button_id, label, command, button_type, icon):
    """Add or update a button in buttons.yaml."""
    check_key(button_id)

    # Read or initialize config
    config = {"buttons": {}}
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                config = yaml.safe_load(f) or {"buttons": {}}
        except Exception as e:
            console.print(f"[red]Error reading config: {e}[/red]")
            sys.exit(1)

    # Build button entry
    if button_type in ("script", "clipboard"):
        entry = {"label": label, "script": command, "type": button_type}
    else:
        entry = {"label": label, "command": command, "type": button_type}

    if icon:
        entry["image"] = icon

    # Validate with Pydantic
    try:
        from config_models import ButtonConfig

        ButtonConfig(**entry)
    except Exception as e:
        console.print(f"[red]Error: Invalid button configuration: {e}[/red]")
        sys.exit(1)

    # Update config
    config.setdefault("buttons", {})[button_id] = entry

    # Write config
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
        console.print(
            f"[green]✓ Button {button_id} configured[/green]: {label} → {command}"
        )
    except Exception as e:
        console.print(f"[red]Error writing config: {e}[/red]")
        sys.exit(1)

    # Restart daemon if running
    status = get_daemon_status()
    if "running" in status and supports_driver():
        console.print("[cyan]Restarting daemon to apply changes...[/cyan]")
        subprocess.run(
            [sys.executable, str(PROJECT_DIR / "cli.py"), "daemon", "restart"],
            cwd=PROJECT_DIR,
            capture_output=True,
        )
        console.print("[green]✓ Daemon restarted[/green]")
    elif not supports_driver():
        console.print(f"[yellow]{OFFLINE}[/yellow]")
    else:
        console.print(
            "[yellow]Daemon not running. Start with: ajazz daemon start[/yellow]"
        )


@button.command()
@click.argument("button_id", type=int)
def remove(button_id):
    """Remove a button from buttons.yaml."""
    check_key(button_id)

    if not CONFIG_FILE.exists():
        console.print("[red]buttons.yaml not found. No button to remove.[/red]")
        sys.exit(1)

    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            config = yaml.safe_load(f) or {"buttons": {}}
    except Exception as e:
        console.print(f"[red]Error reading config: {e}[/red]")
        sys.exit(1)

    buttons = config.get("buttons", {})
    if button_id not in buttons:
        console.print(f"[red]Error: Button {button_id} is not configured[/red]")
        sys.exit(1)

    # Remove button
    del buttons[button_id]

    # Write config
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
        console.print(f"[green]✓ Button {button_id} removed[/green]")
    except Exception as e:
        console.print(f"[red]Error writing config: {e}[/red]")
        sys.exit(1)

    # Restart daemon if running
    status = get_daemon_status()
    if "running" in status and supports_driver():
        console.print("[cyan]Restarting daemon to apply changes...[/cyan]")
        subprocess.run(
            [sys.executable, str(PROJECT_DIR / "cli.py"), "daemon", "restart"],
            cwd=PROJECT_DIR,
            capture_output=True,
        )
        console.print("[green]✓ Daemon restarted[/green]")


@cli.group()
def config():
    """Configuration management commands."""
    pass


@config.command("show")
def show_config():
    """Display current button configuration."""
    buttons = read_config()

    if not buttons:
        console.print("[yellow]No buttons configured[/yellow]")
        return

    table = Table(title="Button Configuration")
    table.add_column("ID", style="cyan")
    table.add_column("Label", style="green")
    table.add_column("Type", style="magenta")
    table.add_column("Command/Script", style="blue")

    for button_id, config_item in buttons.items():
        label = config_item.get("label", f"Button {button_id}")
        button_type = config_item.get("type", "shell")
        command = config_item.get("command") or config_item.get("script", "")
        command_preview = command[:60] + "..." if len(command) > 60 else command

        table.add_row(str(button_id), label, button_type, command_preview)

    console.print(table)


@config.command()
def validate():
    """Validate buttons.yaml syntax and structure."""
    from config_models import AjazzConfig

    try:
        with open(CONFIG_FILE, encoding="utf-8") as f:
            config_data = yaml.safe_load(f)
            AjazzConfig(**config_data)
        console.print("[green]✓ Configuration is valid[/green]")
    except FileNotFoundError:
        console.print(
            f"[red]✗ {CONFIG_FILE} not found.[/red] "
            "Add a button with [bold]ajazz button set[/bold]"
        )
        sys.exit(1)
    except yaml.YAMLError as e:
        console.print(f"[red]✗ YAML syntax error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]✗ Configuration error: {e}[/red]")
        sys.exit(1)


@cli.group()
def device():
    """Device connection and status commands."""
    pass


@device.command()
def status():
    """Show device connection status."""
    daemon_status = get_daemon_status()

    # Check daemon status
    if "running" not in daemon_status:
        console.print(
            "[yellow]ℹ Daemon not running[/yellow] — Start with: ajazz daemon start"
        )
        return

    # Daemon is running, check logs for device info
    if not LOG_FILE.exists():
        console.print("[cyan]Daemon running[/cyan]")
        console.print("  Status: [green]Running[/green]")
        return

    try:
        log_content = LOG_FILE.read_text(encoding="utf-8")
        log_lines = log_content.strip().split("\n")

        # Look for latest "Connected to" line
        device_info = None
        for line in reversed(log_lines):
            if "Connected to" in line and "Listening" not in line:
                device_info = line
                break

        if device_info:
            console.print("[green]✓ Device connected[/green]")
            console.print(f"  Daemon: {daemon_status}")

            # Extract device path and firmware info
            if "/dev/hidraw" in device_info:
                parts = device_info.split("Connected to ")
                if len(parts) > 1:
                    device_path = parts[1].strip()
                    console.print(f"  Device: [cyan]{device_path}[/cyan]")
            if "firmware:" in device_info:
                firmware = device_info.split("firmware: ")[1].rstrip(")")
                console.print(f"  Firmware: [blue]{firmware}[/blue]")
        else:
            # Check for error messages
            for line in reversed(log_lines[-20:]):
                if "ERROR" in line and "device" in line.lower():
                    console.print("[yellow]✗ Device error detected[/yellow]")
                    console.print(f"  {line}")
                    return

            console.print("[cyan]Daemon running[/cyan]")
            console.print("  Status: [green]Running[/green]")
            console.print("  [dim]No device info in recent logs[/dim]")

    except Exception as e:
        console.print(f"[red]Error reading daemon status: {e}[/red]")
        sys.exit(1)


@cli.group()
def image():
    """Button image management commands."""
    pass


@image.command("set")
@click.argument("button_id", type=int)
@click.option("--url", help="Download image from URL")
@click.option("--file", "file_path", help="Use local image file")
@click.option(
    "--generate", help="Generate image from text prompt (requires GOOGLE_API_KEY)"
)
def set_image(button_id, url, file_path, generate):
    """Set button image from URL, local file, or AI-generated prompt."""
    check_key(button_id)

    # Validate that exactly one source is provided
    sources = sum([bool(url), bool(file_path), bool(generate)])
    if sources != 1:
        console.print(
            "[red]Error: Provide exactly one source: --url, --file, or --generate[/red]"
        )
        sys.exit(1)

    # Determine source and process image
    try:
        if url:
            console.print(f"[cyan]Downloading image from {url}...[/cyan]")
            source = url
        elif file_path:
            console.print(f"[cyan]Loading image from {file_path}...[/cyan]")
            source = file_path
        else:  # generate
            console.print(f"[cyan]Generating image: '{generate}'...[/cyan]")
            source = f"generate:{generate}"

        from image_engine import process_image

        image_path = process_image(source, button_id)
        console.print(f"[green]✓ Image processed: {image_path}[/green]")

        # Update buttons.yaml with image path
        config = {"buttons": {}}
        if CONFIG_FILE.exists():
            with open(CONFIG_FILE, encoding="utf-8") as f:
                config = yaml.safe_load(f) or {"buttons": {}}

        if button_id not in config.get("buttons", {}):
            console.print(
                f"[yellow]Warning: Button {button_id} not configured. "
                "Image saved but button needs to be configured first.[/yellow]"
            )
            config.setdefault("buttons", {})[button_id] = {"image": image_path}
        else:
            config["buttons"][button_id]["image"] = image_path

        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
        console.print("[green]✓ Updated buttons.yaml[/green]")

        # Restart daemon if running
        status = get_daemon_status()
        if "running" in status and supports_driver():
            console.print("[cyan]Restarting daemon to apply image...[/cyan]")
            subprocess.run(
                [sys.executable, str(PROJECT_DIR / "cli.py"), "daemon", "restart"],
                cwd=PROJECT_DIR,
                capture_output=True,
            )
            console.print("[green]✓ Daemon restarted[/green]")
        elif not supports_driver():
            console.print(f"[yellow]{OFFLINE}[/yellow]")
        else:
            console.print(
                "[yellow]Daemon not running. Start with: ajazz daemon start[/yellow]"
            )

    except ValueError as e:
        console.print(f"[red]Error: {e}[/red]")
        sys.exit(1)
    except Exception as e:
        console.print(f"[red]Error processing image: {e}[/red]")
        sys.exit(1)


@image.command()
@click.argument("button_id", type=int)
def clear(button_id):
    """Remove image from button."""
    check_key(button_id)

    if not CONFIG_FILE.exists():
        console.print("[yellow]buttons.yaml not found[/yellow]")
        return

    config = yaml.safe_load(CONFIG_FILE.read_bytes()) or {"buttons": {}}
    if button_id not in config.get("buttons", {}):
        console.print(f"[yellow]Button {button_id} not configured[/yellow]")
        return

    button_config = config["buttons"][button_id]
    if "image" not in button_config:
        console.print(f"[yellow]Button {button_id} has no image[/yellow]")
        return

    del button_config["image"]
    CONFIG_FILE.write_text(
        yaml.dump(config, default_flow_style=False, allow_unicode=True),
        encoding="utf-8",
    )
    console.print(f"[green]✓ Image removed from button {button_id}[/green]")

    # Restart daemon if running
    status = get_daemon_status()
    if "running" in status and supports_driver():
        console.print("[cyan]Restarting daemon...[/cyan]")
        subprocess.run(
            [sys.executable, str(PROJECT_DIR / "cli.py"), "daemon", "restart"],
            cwd=PROJECT_DIR,
            capture_output=True,
        )
        console.print("[green]✓ Daemon restarted[/green]")


@image.command()
@click.argument("button_id", type=int)
def show_image(button_id):
    """Show image path for button."""
    check_key(button_id)

    buttons = read_config()
    if button_id not in buttons:
        console.print(f"[yellow]Button {button_id} not configured[/yellow]")
        return

    button_config = buttons[button_id]
    image_path = button_config.get("image")
    if image_path:
        console.print(f"[cyan]Button {button_id} image:[/cyan] {image_path}")
    else:
        console.print(f"[yellow]Button {button_id} has no image[/yellow]")


@cli.command()
@click.option(
    "--lines",
    "-n",
    type=int,
    default=20,
    help="Number of log lines to show (default: 20)",
)
def logs(lines):
    """Show last N lines from daemon log file."""
    if not LOG_FILE.exists():
        console.print(
            "[yellow]Log file not found. Start daemon with: ajazz daemon start[/yellow]"
        )
        return

    try:
        log_content = LOG_FILE.read_text(encoding="utf-8")
        log_lines = log_content.strip().split("\n")

        # Get last N lines
        last_lines = log_lines[-lines:] if len(log_lines) > lines else log_lines

        if not last_lines:
            console.print("[yellow]Log file is empty[/yellow]")
            return

        console.print(
            Panel(
                "\n".join(last_lines),
                title=f"Daemon Log (last {len(last_lines)} lines)",
                border_style="cyan",
            )
        )
    except Exception as e:
        console.print(f"[red]Error reading log file: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    cli()

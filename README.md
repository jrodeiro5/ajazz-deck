<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/jrodeiro5/ajazz-deck/main/assets/logo-dark.svg">
  <img src="https://raw.githubusercontent.com/jrodeiro5/ajazz-deck/main/assets/logo-light.svg" alt="AJAZZ Deck" height="120">
</picture>

**Your macro pad. Controlled by AI.**

Map the 15 keys of an AJAZZ AKP153 to commands, scripts and icons.<br>
Edit them in your terminal or let an AI agent do it over MCP.

[![Release](https://img.shields.io/github/v/release/jrodeiro5/ajazz-deck?color=E0302C)](https://github.com/jrodeiro5/ajazz-deck/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/jrodeiro5/ajazz-deck/ci.yml?color=E0302C&label=CI)](https://github.com/jrodeiro5/ajazz-deck/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-E0302C)](https://github.com/jrodeiro5/ajazz-deck/blob/main/LICENSE)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-E0302C)

[Quick start](#quick-start) · [CLI](#cli-reference) · [Key icons](#key-icons) · [MCP](#mcp-server) · [macOS demo](#macos-demo) · [Website](https://ajazzdeck.lovable.app/)

<img src="https://raw.githubusercontent.com/jrodeiro5/ajazz-deck/main/assets/hero.svg" alt="Illustration: pressing a deck key runs the command assigned to it in buttons.yaml" width="100%">

</div>

## See it work

Open the deck, assign a key and check the result. No hardware needed.

![Recording: ajazz opens with an animated welcome, key 7 is assigned to "uv run pytest", and ajazz button list shows it](https://raw.githubusercontent.com/jrodeiro5/ajazz-deck/main/assets/demo.gif)

## What you get

| | |
|---|---|
| **Terminal editor** | Browse the grid with the arrow keys and edit any key. It never runs a command. |
| **Daemon** | Runs your commands when you press a key, on Linux, WSL2, macOS (beta) and Windows (experimental). On native Linux it starts when the deck is plugged in. |
| **Key icons** | From a URL, a local file or a Gemini prompt. |
| **MCP server** | Read-only by default. Changes need `AJAZZ_MCP_ADMIN=1`. |
| **macOS demo** | A Swift program that draws directly on an AKP153E rev. 2. |

## Quick start

You need Python 3.12+, [uv](https://docs.astral.sh/uv/), an AJAZZ AKP153 connected
via USB and one of these systems:

| System | Editor and MCP | Run commands from the keys |
|---|---|---|
| Linux | ✅ | ✅ |
| Windows with WSL2 and usbipd | ✅ | ✅ |
| macOS | ✅ | Beta |
| Windows without WSL2 | Experimental | Experimental, not tested with a physical deck |

On macOS and Windows the daemon also knows the protocol of 28 other decks: the
AKP153 rebrands (5 × 3) and the AKP03/N3 family (3 × 3, six keys with a display;
knobs are ignored). Only the AKP153E rev. 2 was tested with real hardware. The
list is `MODELS` in `mac_hid.py`. For a 3 × 3 deck set `layout: {columns: 3, rows: 3}`.

```bash
# 1. Install
git clone https://github.com/jrodeiro5/ajazz-deck
cd ajazz-deck
uv sync
sudo ./install/udev/install.sh        # Linux only: USB permissions and autostart

# 2. Assign your keys
cp buttons.example.yaml buttons.yaml
uv run ajazz tui

# 3. Start the daemon and press a key
uv run ajazz daemon start
```

From 0.4.1 you can also install from PyPI, without a checkout. Use an isolated
install: the package ships generic module names (`cli`, `deck`, `paths`) that
can collide in a shared environment.

```bash
uv tool install ajazz-deck      # or: pipx install ajazz-deck
ajazz button set 1 --label Hello --command 'echo hello'
ajazz daemon start
```

An installed package keeps `buttons.yaml`, `deck.log` and icons in
`~/.config/ajazz`. On Linux, install hidapi first
(`sudo apt install libhidapi-hidraw0`); the udev rules in `install/udev` still
come from a checkout.

The examples below use `ajazz` directly. Activate the environment first with
`source .venv/bin/activate`, or prefix them with `uv run`.

<details>
<summary><b>Autostart on Linux and WSL</b></summary>

### Linux (native)

```bash
sudo ./install/udev/install.sh
# Unplug and replug AKP153 — daemon starts automatically
```

### WSL (Windows Subsystem for Linux)

See [install/wsl/README-WSL.md](https://github.com/jrodeiro5/ajazz-deck/blob/main/install/wsl/README-WSL.md)

**Warning:** udev autostart is not supported in WSL.
Use usbipd to attach the device, then start the daemon manually
or via Task Scheduler.

</details>

## Terminal editor

| Native view (Rust) | Portable view (Python) |
|---|---|
| ![Native grid with key 7 selected](https://raw.githubusercontent.com/jrodeiro5/ajazz-deck/main/assets/tui.png) | ![Portable grid with key 2 selected](https://raw.githubusercontent.com/jrodeiro5/ajazz-deck/main/assets/tui-portable.png) |
| `cargo install --locked --path tui` | Included, no Cargo needed |

Run `ajazz` for the animated welcome or `ajazz tui` to go straight to the grid.
The native view is used when `ajazz-tui` is on your PATH; `--python` forces the portable one.

| Key | Action |
|---|---|
| Arrows or `h` `j` `k` `l` | Move |
| `e` (or Enter in the native view) | Edit label, action and icon path |
| `r` | Reload |
| `q` | Quit |

Saving writes a new YAML file and keeps the original beside it as a private
`.ajazz-backup-*` file. Comments and formatting survive only in the backup.
Restart the daemon to pick up saved changes.

<details>
<summary><b>Motion, privacy and redirected output</b></summary>

- `ajazz tui --no-motion` turns off the focus transition. `NO_COLOR=1 ajazz` keeps the welcome static.
- The native renderer receives labels, key types, icon paths and layout data, never the assigned commands. Python validates and saves the assignments.
- When redirected, `ajazz tui` prints one snapshot and exits.

</details>

<details>
<summary><b>Other grid sizes (offline only)</b></summary>

The editor and MCP use logical keys numbered from 1, left to right. Omit
`layout` for the standard 5 × 3 deck. For example, to edit 24 assignments
offline, start a separate YAML file with:

```yaml
layout: {columns: 6, rows: 4}
buttons:
  24: {label: Terminal, command: xterm}
```

Select that file with `AJAZZ_CONFIG=/path/to/profile.yaml`. The editor accepts
1–12 columns and 1–8 rows. This does not add USB drivers: the daemon only
accepts 5 × 3, plus 3 × 3 on macOS and Windows.

</details>

## How it fits together

```mermaid
flowchart LR
    UI["ajazz tui"] --> YAML["buttons.yaml"]
    CLI["ajazz button set"] --> YAML
    MCP["MCP server"] --> YAML
    YAML -->|on start| D["Daemon"]
    D -->|Linux, WSL2| SDK["StreamDock SDK"]
    D -->|macOS, Windows: hidapi| Keys
    SDK --> Keys["15 physical keys"]
    Mac["Standalone Swift demo"] -->|IOKit| Keys
    Probe["Linux probe"] -.->|experimental hidapi| Keys
```

## buttons.yaml format

```yaml
buttons:
  1:
    label: "My Button"
    command: "your-shell-command"
    type: "shell"                          # shell, clipboard, or script
    image: "icons/my-icon.png"             # optional: path to .png icon (96×96)
  2:
    label: "With Script"
    script: "echo hello | xclip"
    type: "script"
```

See `buttons.example.yaml` for a complete working example with 6 buttons.

## CLI Reference

```bash
# Daemon Management
ajazz daemon start|stop|restart|status
ajazz logs [--lines N]                  # Show last N lines from deck.log 
                                         # (default: 20)

# Button Configuration
ajazz button list                       # Show all configured buttons
ajazz button show <id>                  # Show button details
ajazz button test <id>                  # Test button command execution
ajazz button set <id> --label TEXT --command TEXT 
  [--type shell|clipboard|script] [--icon PATH]
ajazz button remove <id>                # Remove button from configuration

# Button Images
ajazz image set <id> --url URL          # Set image from URL (auto-resizes to 96×96)
ajazz image set <id> --file PATH        # Set image from local file
ajazz image set <id> --generate PROMPT  # Generate image with Gemini (requires GOOGLE_API_KEY)
ajazz image show-image <id>             # Show button's current image path
ajazz image clear <id>                  # Remove image from button

# Configuration & Status
ajazz config show                       # Display button configuration
ajazz config validate                   # Validate buttons.yaml syntax
```

## Key icons

### Setup

```bash
# 1. Install dependencies (included in uv sync)
uv sync

# 2. Create .env for AI image generation (optional)
cp .env.example .env
# Get a free Google Gemini API key: https://aistudio.google.com/apikey
# Add it to .env: GOOGLE_API_KEY=your-api-key
```

### CLI Usage

```bash
# Set from URL
ajazz image set 1 --url https://example.com/icon.png

# Set from local file
ajazz image set 2 --file icons/my-icon.png

# Generate with AI (requires GOOGLE_API_KEY in .env)
ajazz image set 3 --generate "red button with checkmark"

# Show current image
ajazz image show-image 1

# Remove image from button
ajazz image clear 1
```

<details>
<summary><b>Image format and storage</b></summary>

- **Image Format**: PNG (converted internally to JPEG for device)
- **Dimensions**: 96×96 pixels (auto-resized)
- **Storage**: Icons saved to `icons/{button_id}.png`, or `<config name>.icons/` next to a profile set with `AJAZZ_CONFIG`
- **Generation vs. Display**: Images are generated and saved successfully, but will only display on the physical AKP153 device when the daemon is running and the device is connected. The generation process always succeeds; device display depends on daemon state.

</details>

<details>
<summary><b>Gemini API key: three ways to set it</b></summary>

AI image generation (`ajazz image set --generate`) requires a Google Gemini API key.
There are three ways to provide `GOOGLE_API_KEY`:

#### Option A: `.env` file (recommended for CLI use)

```bash
cp .env.example .env
# Edit .env and set your key:
# GOOGLE_API_KEY=your-google-api-key-here
```

The `.env` file is loaded automatically at startup and is gitignored.

#### Option B: Shell environment variable

```bash
export GOOGLE_API_KEY="your-google-api-key-here"
# Add to ~/.bashrc or ~/.zshrc to persist across sessions
```

#### Option C: `env` field in `.mcp.json` (for MCP users)

```json
{
  "mcpServers": {
    "ajazz-deck": {
      "type": "stdio",
      "command": "uv",
      "args": ["run", "python3", "/absolute/path/to/ajazz-deck/mcp_server.py"],
      "cwd": "/absolute/path/to/ajazz-deck",
      "env": {
        "GOOGLE_API_KEY": "your-key-here"
      }
    }
  }
}
```

**Note:** When using Claude Code MCP, Option C takes priority over Options A and B,
since the MCP server process inherits only the env vars defined in `.mcp.json`.

Get a free API key at <https://aistudio.google.com/apikey>.

</details>

## MCP Server

Let Claude Code, Windsurf, Zed or any other MCP client work with the deck.

```bash
# 1. Copy the example config template
cp .mcp.json.example .mcp.json

# 2. Edit .mcp.json with your absolute paths
nano .mcp.json
# Change "/absolute/path/to/ajazz-deck" to your actual installation path

# 3. (Optional) Add GOOGLE_API_KEY to .mcp.json for AI image generation
#    See "Gemini API key" above for all options

# 4. Register with Claude Code (from this project directory)
claude mcp add --transport stdio ajazz-deck \
  -- ajazz-mcp
```

| Tools | Available |
|---|---|
| `get_layout` `get_button` `list_buttons` `validate_config` `daemon_status` | Always |
| `set_button` `remove_button` | `AJAZZ_MCP_ADMIN=1` |
| `set_button_image_from_url` `set_button_image_from_prompt` `clear_button_image` | `AJAZZ_MCP_ADMIN=1` |
| `daemon_start` `daemon_stop` `get_logs` | `AJAZZ_MCP_ADMIN=1` |

### Permissions and skill discovery

FastMCP 4.2 clients can load `skill://ajazz-deck/SKILL.md` on demand.
Check the catalog with `uv run fastmcp list mcp_server.py --skills`.
The default server registers only `get_layout`, `get_button`, `list_buttons`,
`validate_config` and `daemon_status`. Assignments may contain command text:
use a trusted client even for read access. To allow changes, logs and daemon
control, start a separate trusted process with `AJAZZ_MCP_ADMIN=1 ajazz-mcp`.
This grants all 13 tools to every client of that process, not per-call approval.

<details>
<summary><b>Generate a local client and skill</b></summary>

From the checkout, generate a client and its `SKILL.md` together with the
locked FastMCP version. Choose an empty output directory, **not** the project
root: the repository already has a `cli.py`.

```bash
out=$(mktemp -d)
uv run --frozen fastmcp generate-cli mcp_server.py "$out/ajazz.py"
uv run --frozen python "$out/ajazz.py" --help
```

Keep the two files together. Run the generated commands from the checkout
so the client can locate `mcp_server.py`. Regenerate after tool changes.
Review commands before assigning them to hardware keys. The generated skill
describes the tools available at generation time; it does not enforce permissions.

</details>

## macOS demo

<p align="center"><img src="https://raw.githubusercontent.com/jrodeiro5/ajazz-deck/main/assets/macos-keys.png" alt="The 15 key images drawn by the Swift demo, with a counter on each key" width="420"></p>

The standalone Swift demo draws on an **AKP153E rev. 2** without the daemon.
[Direct HID image upload](https://github.com/jrodeiro5/ajazz-deck/blob/main/research/hid-protocol/README.md) was verified on all
15 keys on macOS using 1024-byte reports and 95×95 JPEGs. It does not run shell
commands, read your configuration or require the Linux SDK.

```bash
swiftc -O examples/macos/Deck.swift -o /tmp/ajazz-demo
/tmp/ajazz-demo --preview /tmp/ajazz-preview  # 15 PNGs; no USB access
```

With other deck controllers stopped, run `/tmp/ajazz-demo --device` to clear the
display and draw the counters. Tap a key to increment it or hold for 0.8 seconds
to reset it. Stop with Ctrl-C. On Linux the daemon uses StreamDock; the
[Linux probe](https://github.com/jrodeiro5/ajazz-deck/blob/main/research/hid-protocol/README.md#linux-probe) tests the raw protocol
separately.

## Troubleshooting

<details>
<summary><b>Device, daemon, MCP and WSL problems</b></summary>

#### Device not found

- Ensure AKP153 is connected via USB
- Check `ajazz device status` for device information
- On Linux, verify user is in the `input` group: `sudo usermod -a -G input $USER`

#### Daemon won't start

- Validate configuration: `ajazz config validate`
- Check logs: `tail -f deck.log` (installed package: `~/.config/ajazz/deck.log`)
- Ensure no other daemon is running: `ajazz daemon status`

#### MCP server issues

- Verify .mcp.json has correct absolute paths
- Check environment variables are set
- Ensure dependencies are installed: `uv sync`

#### WSL issues

- Follow [install/wsl/README-WSL.md](https://github.com/jrodeiro5/ajazz-deck/blob/main/install/wsl/README-WSL.md) for usbipd setup
- Manually attach device: `usbipd attach --wsl --hardware-id 0300:3010`

</details>

<details>
<summary><b>Logs</b></summary>

```bash
tail -f deck.log        # real-time logs (installed: ~/.config/ajazz/deck.log)
LOG_LEVEL=DEBUG ajazz daemon start   # verbose mode
```

</details>

## Contributing

See [CONTRIBUTING.md](https://github.com/jrodeiro5/ajazz-deck/blob/main/CONTRIBUTING.md), the [code of conduct](https://github.com/jrodeiro5/ajazz-deck/blob/main/CODE_OF_CONDUCT.md) and the
[security policy](https://github.com/jrodeiro5/ajazz-deck/blob/main/SECURITY.md). Recordings are reproducible with [VHS](https://github.com/charmbracelet/vhs):
`vhs assets/demo.tape`.

## License

MIT — vendored SDK from MiraboxSpace/StreamDock-Device-SDK

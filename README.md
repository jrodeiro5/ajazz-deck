<p align="center"><img src="assets/logo.svg" alt="ajazz-deck" height="96"></p>

# ajazz-deck

Map the 15 keys of an AJAZZ AKP153 to commands, scripts and icons. Edit the
layout in your terminal, then use the Linux daemon to run the assignments.

On a Mac with an AKP153E rev. 2? Start with the [Swift demo](#image-support).
It draws directly on the deck and works without the Linux daemon.

## Requirements

- Linux (Ubuntu/Debian recommended) or WSL2 with usbipd
- Python 3.12+
- [uv](https://docs.astral.sh/uv/) package manager
- AJAZZ AKP153 connected via USB

## Quick Start

```bash
# 1. Clone
git clone https://github.com/jrodeiro5/ajazz-deck
cd ajazz-deck

# 2. Install dependencies
uv sync
sudo ./install/udev/install.sh

# 3. Configure your buttons
cp buttons.example.yaml buttons.yaml
uv run ajazz tui   # edit with your commands

# 4. Start the daemon
ajazz daemon start    # works directly, no uv run needed

# 5. Press a button on your AKP153 — it runs your command
```

## Autostart on Device Connect

### Linux (native)

```bash
sudo ./install/udev/install.sh
# Unplug and replug AKP153 — daemon starts automatically
```

### WSL (Windows Subsystem for Linux)

See [install/wsl/README-WSL.md](install/wsl/README-WSL.md)

> ⚠️ udev autostart is not supported in WSL.
> Use usbipd to attach the device, then start the daemon manually
> or via Task Scheduler.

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
ajazz image show <id>                   # Show button's current image path
ajazz image clear <id>                  # Remove image from button

# Configuration & Status
ajazz config show                       # Display button configuration
ajazz config validate                   # Validate buttons.yaml syntax
```

## Find a key without plugging in the deck

![Keyboard navigation with the Rust renderer](assets/native.gif)

### Native terminal view (optional)

```bash
cargo install --locked --path tui
uv run ajazz tui
```

With `ajazz-tui` on your PATH, the grid uses Rust, Ratatui and Crossterm.
The focus indicator glides between columns for 145 ms, then waits for input.
Use Enter or **e** to edit. Python still validates and saves the assignments.
Only labels, key types, icon paths and layout data go to the renderer, not
the assigned commands.

[Assigned key](assets/native-1.png) · [Empty key](assets/native-9.png)

### Portable view

Without Cargo, use `uv run ajazz tui` directly. Pass `--python` to force
the Rich view even with the native binary installed.

![Portable terminal view](assets/tui.gif)

[Assigned key](assets/tui-1.png) · [Empty key](assets/tui-9.png) ·
Run `ajazz` for the animated welcome. Press Enter to open the deck or
`q` / Escape to quit. `ajazz tui` skips the welcome; `ajazz tui --no-motion`
starts the editor without animations. `NO_COLOR=1 ajazz` keeps the welcome static.

Run `uv run ajazz tui` after copying the example configuration. The grid
matches the physical layout. Use the arrow keys or **h j k l** to move,
**e** to edit the label, action and icon path, **r** to reload, and **q** to quit.
Press Enter to keep a field's current value. The editor never runs a button.
When redirected, it prints one snapshot and exits.

Saving writes a new YAML file and keeps the original beside it as a private
`.ajazz-backup-*` file. Comments and formatting survive only in the backup.
Restart the Linux daemon to pick up saved changes.

```mermaid
flowchart LR
    UI["ajazz tui"] --> YAML["buttons.yaml"]
    CLI["ajazz button set"] --> YAML
    YAML -->|on start| D["Linux daemon"]
    D --> SDK["StreamDock SDK"]
    SDK --> Keys["15 physical keys"]
    Mac["Standalone Swift demo"] -->|IOKit| Keys
    Probe["Linux probe"] -.->|experimental hidapi| Keys
```

### Other layouts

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
accepts 5 × 3 and the HID examples target the AKP153E rev. 2.

## Image Support

**AKP153E rev. 2:** [Direct HID image upload](research/hid-protocol/README.md)
was verified on all 15 keys on macOS using 1024-byte reports and 95×95 JPEGs.
The standalone Swift demo uses system symbols and counters. It does not
run shell commands, read your configuration or require the Linux SDK.

```bash
swiftc -O examples/macos/Deck.swift -o /tmp/ajazz-demo
/tmp/ajazz-demo --preview /tmp/ajazz-preview  # 15 upright PNGs; no USB access
```

With other deck controllers stopped, run `/tmp/ajazz-demo --device` to
clear the display and draw the counters. Tap a key to increment it or hold
for 0.8 seconds to reset it. Stop with Ctrl-C. The Linux daemon still uses
StreamDock; the [Linux probe](research/hid-protocol/README.md#linux-probe)
tests the raw protocol separately.

Set custom button icons on the AKP153 display — from image URLs, local files,
or AI-generated with Gemini.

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
ajazz image show 1

# Remove image from button
ajazz image clear 1
```

### MCP Tools (Claude Code)

```python
# Set image from URL
set_button_image_from_url(button_id=1, url="https://...")

# Generate image from text
set_button_image_from_prompt(button_id=2, prompt="red stop sign")

# Remove image
clear_button_image(button_id=3)
```

### Technical Details

- **Image Format**: PNG (converted internally to JPEG for device)
- **Dimensions**: 96×96 pixels (auto-resized)
- **Storage**: Icons saved to `icons/{button_id}.png`, or `<config name>.icons/` next to a profile set with `AJAZZ_CONFIG`
- **Generation vs. Display**: Images are generated and saved successfully, but will only display on the physical AKP153 device when the daemon is running and the device is connected. The generation process always succeeds; device display depends on daemon state.

## API Keys & Image Generation

AI image generation (`ajazz image set --generate`) requires a Google Gemini API key.
There are three ways to provide `GOOGLE_API_KEY`:

### Option A: `.env` file (recommended for CLI use)

```bash
cp .env.example .env
# Edit .env and set your key:
# GOOGLE_API_KEY=your-google-api-key-here
```

The `.env` file is loaded automatically at startup and is gitignored.

### Option B: Shell environment variable

```bash
export GOOGLE_API_KEY="your-google-api-key-here"
# Add to ~/.bashrc or ~/.zshrc to persist across sessions
```

### Option C: `env` field in `.mcp.json` (for MCP users)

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

> **Note:** When using Claude Code MCP, Option C takes priority over Options A and B,
> since the MCP server process inherits only the env vars defined in `.mcp.json`.

Get a free API key at <https://aistudio.google.com/apikey>.

## MCP Server (Claude Code Integration)

Control the AKP153 macro pad programmatically from Claude Code, Windsurf, or Zed.

### Discover the skill over MCP

FastMCP 4.2 clients can load `skill://ajazz-deck/SKILL.md` on demand.
Check the catalog with `uv run fastmcp list mcp_server.py --skills`.
The default server registers only `get_layout`, `get_button`, `list_buttons`,
`validate_config` and `daemon_status`. Assignments may contain command text:
use a trusted client even for read access. To allow changes, logs and daemon
control, start a separate trusted process with `AJAZZ_MCP_ADMIN=1 ajazz-mcp`.
This grants all 13 tools to every client of that process, not per-call approval.

### Generate a local client and skill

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

### MCP Setup

```bash
# 1. Copy the example config template
cp .mcp.json.example .mcp.json

# 2. Edit .mcp.json with your absolute paths
nano .mcp.json
# Change "/absolute/path/to/ajazz-deck" to your actual installation path

# 3. (Optional) Add GOOGLE_API_KEY to .mcp.json for AI image generation
#    See "API Keys & Image Generation" section below for all options

# 4. Register with Claude Code (from this project directory)
claude mcp add --transport stdio ajazz-deck \
  -- ajazz-mcp
```

### Available Tools

- `get_layout` — Dimensions, free keys and compatibility with the 5 × 3 driver
- `get_button` — Read one assignment by logical key number
- `validate_config` — Check the configuration without running actions

- `list_buttons` — Show all configured buttons
- `set_button` — Add/update a button configuration
- `remove_button` — Delete a button
- `daemon_status` — Check if daemon is running

- `daemon_start` — Start the daemon

- `daemon_stop` — Stop the daemon

- `get_logs` — Retrieve daemon logs

**Image Tools:**

- `set_button_image_from_url` — Download image from URL and set as button icon

- `set_button_image_from_prompt` — Generate button icon with Gemini AI

- `clear_button_image` — Remove image from button

### Example Usage

```python
from mcp_server import set_button, daemon_start

# Add a button
set_button(button_id=1, label="Terminal", command="xterm")

# Start daemon if not running
daemon_start()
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

## Logging

```bash
tail -f deck.log        # real-time logs
LOG_LEVEL=DEBUG ajazz daemon start   # verbose mode
```

## Troubleshooting

### Device not found

- Ensure AKP153 is connected via USB
- Check `ajazz device status` for device information
- On Linux, verify user is in the `input` group: `sudo usermod -a -G input $USER`

### Daemon won't start

- Validate configuration: `ajazz config validate`
- Check logs: `tail -f deck.log`
- Ensure no other daemon is running: `ajazz daemon status`

### MCP server issues

- Verify .mcp.json has correct absolute paths
- Check environment variables are set
- Ensure dependencies are installed: `uv sync`

### WSL issues

- Follow [install/wsl/README-WSL.md](install/wsl/README-WSL.md) for usbipd setup
- Manually attach device: `usbipd attach --wsl --hardware-id 0300:3010`

## License

MIT — vendored SDK from MiraboxSpace/StreamDock-Device-SDK

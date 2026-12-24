# Regenerate from the repository root: vhs assets/demo.tape
# Needs ajazz-tui (cargo install --locked --path tui) on PATH.
Output assets/demo.gif
Require ajazz-tui
Set Shell bash
Set FontFamily "Menlo"
Set FontSize 20
Set Width 1200
Set Height 640
Set Padding 24
Set Framerate 24
Set Theme { "background": "#0d1117", "foreground": "#e6edf3", "cursor": "#e0302c", "black": "#30363d", "red": "#ff7b72", "green": "#3fb950", "yellow": "#d29922", "blue": "#58a6ff", "magenta": "#bc8cff", "cyan": "#39c5cf", "white": "#e6edf3", "brightBlack": "#6e7681", "brightRed": "#ffa198", "brightGreen": "#56d364", "brightYellow": "#e3b341", "brightBlue": "#79c0ff", "brightMagenta": "#d2a8ff", "brightCyan": "#56d4dd", "brightWhite": "#ffffff" }

Hide
Type "rm -rf /tmp/ajazz-demo && mkdir /tmp/ajazz-demo && cp buttons.example.yaml /tmp/ajazz-demo/buttons.yaml" Enter
Type "export AJAZZ_CONFIG=/tmp/ajazz-demo/buttons.yaml PATH=$PWD/.venv/bin:$PATH" Enter
Type "clear" Enter
Sleep 1s
Show

Type@70ms "ajazz"
Sleep 400ms
Enter
Sleep 2.5s
Enter
Sleep 1.5s
Right@350ms 3
Down@350ms 1
Left@350ms 2
Sleep 500ms
Enter
Sleep 700ms
Type@60ms "Tests"
Enter
Sleep 300ms
Enter
Sleep 300ms
Type@60ms "uv run pytest"
Enter
Sleep 300ms
Enter
Sleep 600ms
Type "y"
Enter
Sleep 1.5s
Space
Sleep 1.8s
Screenshot assets/tui.png
Type "q"
Sleep 400ms
Type@60ms "ajazz button list"
Enter
Sleep 3s

# vhs assets/portable.tape (portable Rich view, no Cargo needed)
Output "/tmp/ajazz-portable.gif"
Set Shell bash
Set FontFamily "Menlo"
Set FontSize 20
Set Width 1200
Set Height 480
Set Padding 24
Set Theme { "background": "#0d1117", "foreground": "#e6edf3", "cursor": "#e0302c" }
Hide
Type "export AJAZZ_CONFIG=$PWD/buttons.example.yaml PATH=$PWD/.venv/bin:$PATH && clear && ajazz tui --python" Enter
Sleep 2s
Show
Right 1
Sleep 1s
Screenshot assets/tui-portable.png
Hide
Type "q"

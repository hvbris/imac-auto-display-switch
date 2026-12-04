#!/bin/bash
# Installs auto_display_switch.py as a LaunchAgent that starts at login.
set -euo pipefail

LABEL="${LABEL:-com.dave.autodisplayswitch}"
SCRIPT_DIR="$HOME/Scripts"
SCRIPT_PATH="$SCRIPT_DIR/auto_display_switch.py"
PLIST_PATH="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG_PATH="/tmp/autodisplayswitch.log"
HERE="$(cd "$(dirname "$0")" && pwd)"

if [[ "$(uname)" != "Darwin" ]]; then
    echo "This only works on macOS." >&2
    exit 1
fi

# The background service runs /usr/bin/python3, which needs Apple's
# Command Line Developer Tools. Check now so it can't fail silently later.
if ! /usr/bin/python3 -c "pass" >/dev/null 2>&1; then
    echo ""
    echo "Python isn't ready yet."
    echo "If a window asks to install the Command Line Developer Tools, click Install."
    echo "When it finishes, run this installer again."
    exit 1
fi

mkdir -p "$SCRIPT_DIR" "$HOME/Library/LaunchAgents"
cp "$HERE/auto_display_switch.py" "$SCRIPT_PATH"
chmod 755 "$SCRIPT_PATH"

cat > "$PLIST_PATH" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$LABEL</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>$SCRIPT_PATH</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>$LOG_PATH</string>
    <key>StandardErrorPath</key>
    <string>$LOG_PATH</string>
</dict>
</plist>
EOF
chmod 644 "$PLIST_PATH"
plutil -lint "$PLIST_PATH" >/dev/null

# Restart cleanly if an older copy is already loaded
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST_PATH"

echo ""
echo "Installed! Auto Display Switch is now running and will start every time you log in."
echo "If your external monitor is already connected, the iMac screen will turn off in a few seconds."
echo "Activity log: $LOG_PATH"

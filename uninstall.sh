#!/bin/bash
# Stops the watcher and removes its files.
set -uo pipefail

LABEL="${LABEL:-com.dave.autodisplayswitch}"

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist" \
      "$HOME/Scripts/auto_display_switch.py" \
      "$HOME/.config/auto_display_switch.json"

echo "Uninstalled. If the built-in screen is still off, log out and back in to restore it."

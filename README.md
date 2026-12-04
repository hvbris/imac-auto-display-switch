# iMac Auto Display Switch (Apple Silicon)

> **Made for iMacs with Apple Silicon.** It was built and tested on an **iMac M1 (24-inch)** with one external monitor. Intel iMacs and other Macs are not supported or tested. See [Compatibility](#compatibility).

A small macOS background service that turns the iMac's built-in screen **off** when an external monitor is connected, and turns it back **on** when the monitor is unplugged. No clicking through System Settings, no third-party app.

## Why

The built-in display on M1 iMacs has a well-known weak point: over time, its flex (connection) cable can degrade, causing **flickering, black lines or black bars** across the screen. Replacing the display is expensive, often a large share of what the iMac itself is worth. Plugging in an external monitor is far more economical, and the rest of the iMac keeps working perfectly.

The catch is that macOS still treats the failing built-in screen as a second display. Windows open on it, the cursor wanders onto it, and the flicker stays in view. macOS has no setting to switch the built-in screen off automatically when an external monitor is connected, so this does it for you, and turns it back on when you unplug the monitor so the iMac is never left without a screen.

## How it works

- A Python watcher runs at login as a **launchd LaunchAgent** and checks the connected displays every 2 seconds.
- Displays are read through **CoreGraphics** (`CGGetOnlineDisplayList`, `CGGetActiveDisplayList`, `CGDisplayIsBuiltin`) using `ctypes`, with no third-party Python packages.
- The built-in screen is switched with `CGSConfigureDisplayEnabled` from Apple's private **SkyLight** framework, applied for the login session (`kCGConfigureForSession`), so logging out always restores it.
- External monitors are recognized by a **hardware fingerprint** (vendor, model and serial number), because macOS display IDs change every time a cable is replugged.
- A state change must hold for **two checks in a row** before the script acts, so a monitor flickering while it wakes up doesn't make the screen flip back and forth.

## Problems solved along the way

The first version worked when run by hand but failed as a background service. Logging what macOS actually reported uncovered three issues:

1. **The change undid itself.** The original script applied the change with `kCGConfigureForAppOnly`, which reverts as soon as the process exits. Switching to `kCGConfigureForSession` made it stick.

2. **A phantom display replaced the unplugged monitor.** With the built-in screen off and the cable pulled, macOS doesn't leave zero displays. It inserts a stand-in display, so the script still thought a monitor was connected and never turned the iMac back on. Its fingerprint decodes to the ASCII text `unkn` / `virt`:

   ```
   Externals: [12(fp=1970170734-1986622068-0, trusted=False, ...)] | builtin_active=False
   ```

   **Fix:** an external display is only *trusted* once it has been seen while the built-in screen was on. A display that only appears after the iMac screen is off never qualifies. Trusted fingerprints are saved to `~/.config/auto_display_switch.json`.

3. **A long-running process got a stale view of the displays.** After the screen configuration changed, the watcher kept reporting the old display list even minutes after a monitor was reconnected, while a freshly started process saw the monitor immediately. Running a CoreFoundation event loop didn't help.

   **Fix:** the watcher never calls CoreGraphics itself. Every check (`--query`) and every switch (`--set`) runs in a short-lived child process, which always gets an accurate picture. The watcher only keeps state and makes decisions.

Final log from a full unplug and replug cycle:

```
19:47:50 Externals: [12(virtual, trusted=False)] | builtin_active=False | external_present=False
19:47:53 No real external display -> enabling built-in display
19:52:26 Externals: [2(fp=7789-23741-626358, trusted=True)] | builtin_active=True | external_present=True
19:52:29 External display detected -> disabling built-in display
```

## Compatibility

| | |
|---|---|
| **Supported** | iMac with Apple Silicon (M1), tested on the iMac M1 24-inch |
| **Likely to work, untested** | Newer Apple Silicon iMacs (M3, M4) |
| **Not supported** | Intel iMacs and other Macs |

The fixes for the phantom "virtual" display and the stale display list were found on an Apple Silicon iMac. Other Macs may behave differently when the built-in screen is switched off.

## Install

Requires an **iMac with Apple Silicon (M1)** and `/usr/bin/python3` (macOS offers to install the Command Line Developer Tools the first time you run it).

```bash
git clone https://github.com/hvbris/imac-auto-display-switch.git
cd imac-auto-display-switch
./install.sh
```

This copies the script to `~/Scripts/`, writes a LaunchAgent to `~/Library/LaunchAgents/`, and starts it.

**The first time** a monitor is connected, the iMac screen stays on for a few seconds while its fingerprint is recorded, then switches off. After that, switching takes about 3 seconds.

## Use

| Task | Command |
|---|---|
| See what it's doing | `cat /tmp/autodisplayswitch.log` |
| Check it's running | `launchctl list \| grep autodisplay` |
| Restart it | `launchctl kickstart -k gui/$(id -u)/com.dave.autodisplayswitch` |
| Stop it | `launchctl bootout gui/$(id -u)/com.dave.autodisplayswitch` |
| Remove it | `./uninstall.sh` |

If you're ever left with a dark screen, press **Cmd-Shift-Q**, then **Return**, to log out. That restores the built-in screen.

## Resource usage

Measured on an iMac M1 (24-inch) with `top` while the watcher was running:

| Process | CPU | Memory |
|---|---|---|
| Watcher (long-running) | 0.0% | ~7 MB |

The watcher spends almost all of its time asleep between checks. Each check, every 2 seconds, runs in a short-lived child process that finishes in a fraction of a second, too quickly to show up in `top`. Those checks make up most of the real cost, estimated at:

- **CPU:** roughly 30–60 ms per check, so about 2–3% of one core on average, or about 0.3% of the M1's 8 cores combined.
- **Memory:** about 15 MB per check, freed within a fraction of a second.
- **Energy:** a small, steady cost from waking every 2 seconds. On a plugged-in iMac this is negligible.
- **Disk:** a log line only when the display setup changes, plus a heartbeat every 5 minutes.

To check it on your own Mac:

```bash
top -l 2 -stats pid,command,cpu,mem | grep -i python
```

For a figure that includes the brief check processes, open **Activity Monitor → Energy** and look at Python's **Avg Energy Impact**, which averages over the last 8 hours.

To make it lighter, raise `POLL_SECONDS` in `auto_display_switch.py` (for example to `5`). That cuts CPU use and wakeups by about 60%, but switching then takes 5–10 seconds instead of 2–4.

## Limitations

- `CGSConfigureDisplayEnabled` is a **private Apple API**. It works on the macOS version this was tested on, but a future update could change or remove it.
- Tested with one external monitor. Multiple monitors should work (any trusted one keeps the iMac screen off) but haven't been tested.
- Checking every 2 seconds means switching takes 2 to 4 seconds.

## License

MIT. See [LICENSE](LICENSE).

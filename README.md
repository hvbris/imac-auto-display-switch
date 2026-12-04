# Auto Display Switch for iMac (Apple Silicon)

> **Made for iMacs with Apple Silicon.** It was built and tested on an **iMac M1 (24-inch)** with one external monitor. Intel iMacs and other Macs are not supported or tested. See [Compatibility](#compatibility).
>
> *Not affiliated with or endorsed by Apple Inc. Provided as-is, without warranty. Use at your own risk.*

A small macOS background service that turns the iMac's built-in screen **off** when an external monitor is connected, and turns it back **on** when the monitor is unplugged. No clicking through System Settings, no third-party app.

## Why

My M1 iMac's built-in display developed **flickering and black horizontal lines**. Many other owners of the 24-inch M1 iMac have reported the same thing, often starting around two years after purchase. Some repair technicians and owners attribute it to a display cable wearing over time, though Apple hasn't published an official cause. The usual fix is a full display replacement, which owners report being quoted several hundred US dollars for. Plugging in an external monitor is far more economical, and the rest of the iMac keeps working normally.

Reports of the issue:

- Apple Support Community: [Persistent horizontal lines appear on iMac screen](https://discussions.apple.com/thread/255220596) (the main thread, with hundreds of replies)
- Apple Support Community: [Horizontal Lines on Screen of iMac, 24", 2021](https://discussions.apple.com/thread/255742360)
- Apple Support Community: [Persistent horizontal lines and other issues on iMac M1 display](https://discussions.apple.com/thread/255992306)
- Apple Support Community: [M1 iMac Screen Flickering – A Persistent Issue with No Clear Solution](https://discussions.apple.com/thread/255994372)
- MacRumors: [M1 iMac Owners Complain About Horizontal Lines Appearing on Screen](https://www.macrumors.com/2024/10/01/m1-imac-horizontal-lines-issue) (also notes complaints on the MacRumors Forums, Reddit and iFixit Answers)
- TechRadar: [Recall or free repair? Apple M1 iMac users complain of screen fault](https://techradar.com/computing/macs/recall-or-free-repair-apple-m1-imac-users-complain-of-screen-fault-but-claim-apple-is-refusing-to-take-responsibility)
- Tom's Hardware: [Apple Silicon iMacs appear to suffer from screen deterioration after two years](https://www.tomshardware.com/software/macos/apple-silicon-imacs-appear-to-suffer-from-screen-deterioration-after-two-years-flood-of-user-complaints-hit-apple-community-forums)
- iFixit Answers: [Horizontal lines over iMac 24 screen](https://www.ifixit.com/Answers/View/805617)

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

No coding needed. It takes about 5 minutes, and you'll copy and paste three short commands.

**Before you start:** you need an **iMac with Apple Silicon (M1)** and an external monitor. Connect the monitor now and make sure it's working, so you can still see your screen if the iMac display is hard to read.

### Step 1: Download

1. Go to the top of this page, click the green **Code** button, then click **Download ZIP**.
2. Open your **Downloads** folder. If you see a file called `imac-auto-display-switch-main.zip`, double-click it to unzip it.
3. You should now have a folder called **`imac-auto-display-switch-main`** in Downloads. Leave it there.

### Step 2: Open Terminal

Terminal is a built-in Mac app for typing commands.

1. Press **Command (⌘) + Space** to open Spotlight.
2. Type **Terminal** and press **Return**.

A window with a blinking cursor opens.

### Step 3: Make sure Python is ready

Copy this line, paste it into Terminal with **⌘ + V**, and press **Return**:

```
python3 --version
```

- **If it shows something like `Python 3.9.6`,** you're ready. Go to Step 4.
- **If a window asks to install the "Command Line Developer Tools",** click **Install** and wait for it to finish (usually 5–15 minutes). Then run the line above again.

### Step 4: Install

Copy this line, paste it into Terminal, and press **Return**:

```
bash ~/Downloads/imac-auto-display-switch-main/install.sh
```

- If macOS asks whether **Terminal** can access your **Downloads** folder, click **Allow**.
- If you see a notification saying **"Background Items Added"**, that's expected. Leave it on.

When it says **"Installed!"**, you're done. You can close Terminal and delete the downloaded folder.

### Step 5: Try it

Within a few seconds, the iMac screen should turn off and the external monitor should show your desktop. Then:

1. **Unplug the monitor cable.** After about 3 seconds, the iMac screen turns back on.
2. **Plug it back in.** After about 3 seconds, the iMac screen turns off again.

That's it. It now runs in the background and starts by itself every time you log in.

> **First time with a new monitor:** the iMac screen may stay on for a few extra seconds while the tool learns the monitor. This only happens once per monitor.

### If something goes wrong

- **Stuck with a black screen?** Press **⌘ + Shift + Q**, then **Return**. This logs you out and always brings the iMac screen back.
- **Nothing happens when you plug or unplug?** Open Terminal and paste this to see what the tool is doing:
  ```
  cat /tmp/autodisplayswitch.log
  ```
  You can share the result in an [issue](https://github.com/hvbris/imac-auto-display-switch/issues) and I'll take a look.

## Uninstall

Open Terminal, paste these two lines one at a time, and press **Return** after each:

```
launchctl bootout gui/$(id -u)/com.dave.autodisplayswitch
```
```
rm -f ~/Library/LaunchAgents/com.dave.autodisplayswitch.plist ~/Scripts/auto_display_switch.py ~/.config/auto_display_switch.json
```

Then log out and back in to make sure the iMac screen is on.

## Commands for advanced users

| Task | Command |
|---|---|
| See what it's doing | `cat /tmp/autodisplayswitch.log` |
| Check it's running | `launchctl list \| grep autodisplay` |
| Restart it | `launchctl kickstart -k gui/$(id -u)/com.dave.autodisplayswitch` |
| Stop it (until next login) | `launchctl bootout gui/$(id -u)/com.dave.autodisplayswitch` |

Prefer git? `git clone https://github.com/hvbris/imac-auto-display-switch.git && cd imac-auto-display-switch && ./install.sh`

The installer copies the script to `~/Scripts/`, writes a LaunchAgent to `~/Library/LaunchAgents/`, and starts it.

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

## Support

If this saved your iMac from the repair shop, you can buy me a coffee:

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20Me%20a%20Coffee-daev-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/daev)

## License

MIT. See [LICENSE](LICENSE).

## Disclaimer

This is an independent project and is not affiliated with, sponsored by or endorsed by Apple Inc. iMac, Mac, macOS and Apple Silicon are trademarks of Apple Inc., registered in the U.S. and other countries, and are used here only to describe the hardware and software this tool works with.

The software is provided as-is, without warranty of any kind. It relies on an undocumented macOS API and changes your display configuration. Use it at your own risk.

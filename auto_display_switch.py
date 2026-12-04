#!/usr/bin/env python3
"""
Auto display switch for iMac (Apple Silicon).

- Real external display connected -> turn the iMac's built-in display off
- No real external display        -> turn the built-in display back on

Design notes:
- A long-running process gets a stale view of the displays from macOS after
  the configuration changes. So the watcher loop never talks to CoreGraphics
  itself: every check and every switch runs in a fresh child process
  (this same file with --query or --set).
- When the built-in is off and the external is unplugged, macOS puts in a
  virtual stand-in display. Only externals seen while the built-in screen
  was ON are trusted, remembered by vendor/model/serial fingerprint.

Started at login by a LaunchAgent that install.sh sets up.
"""
import json
import os
import subprocess
import sys
import time

POLL_SECONDS = 2      # how often to check
STABLE_CHECKS = 2     # state must hold this many checks in a row before acting
CHILD_TIMEOUT = 15    # seconds before a stuck child process is killed
CACHE_FILE = os.path.expanduser("~/.config/auto_display_switch.json")


def log(msg):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), msg, flush=True)


# ---------------------------------------------------------------------------
# Child-process side: talks to CoreGraphics, does one thing, then exits.
# ---------------------------------------------------------------------------

def load_cg():
    import ctypes
    cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    skylight = ctypes.CDLL('/System/Library/PrivateFrameworks/SkyLight.framework/SkyLight')
    ID, Err, Cfg = ctypes.c_uint32, ctypes.c_int32, ctypes.c_void_p
    for name in ("CGGetOnlineDisplayList", "CGGetActiveDisplayList"):
        fn = getattr(cg, name)
        fn.argtypes = [ctypes.c_uint32, ctypes.POINTER(ID), ctypes.POINTER(ctypes.c_uint32)]
        fn.restype = Err
    for name in ("CGDisplayIsBuiltin", "CGDisplayIsAsleep", "CGDisplayVendorNumber",
                 "CGDisplayModelNumber", "CGDisplaySerialNumber"):
        fn = getattr(cg, name)
        fn.argtypes = [ID]
        fn.restype = ctypes.c_uint32
    cg.CGBeginDisplayConfiguration.argtypes = [ctypes.POINTER(Cfg)]
    cg.CGBeginDisplayConfiguration.restype = Err
    cg.CGCompleteDisplayConfiguration.argtypes = [Cfg, ctypes.c_uint32]
    cg.CGCompleteDisplayConfiguration.restype = Err
    cg.CGCancelDisplayConfiguration.argtypes = [Cfg]
    cg.CGCancelDisplayConfiguration.restype = Err
    skylight.CGSConfigureDisplayEnabled.argtypes = [Cfg, ID, ctypes.c_bool]
    skylight.CGSConfigureDisplayEnabled.restype = Err
    return ctypes, cg, skylight


def child_query():
    """Print a JSON snapshot of the current displays."""
    ctypes, cg, _ = load_cg()

    def lst(fn):
        buf = (ctypes.c_uint32 * 16)()
        n = ctypes.c_uint32()
        if fn(16, buf, ctypes.byref(n)) != 0:
            return None
        return list(buf[:n.value])

    online = lst(cg.CGGetOnlineDisplayList)
    active = lst(cg.CGGetActiveDisplayList)
    if online is None or active is None:
        print(json.dumps({"error": "display list failed"}))
        return
    displays = [{
        "id": d,
        "builtin": bool(cg.CGDisplayIsBuiltin(d)),
        "asleep": bool(cg.CGDisplayIsAsleep(d)),
        "fp": f"{cg.CGDisplayVendorNumber(d)}-{cg.CGDisplayModelNumber(d)}-{cg.CGDisplaySerialNumber(d)}",
    } for d in online]
    print(json.dumps({"online": displays, "active": active}))


def child_set(display_id, enabled):
    """Enable or disable one display for this login session."""
    ctypes, cg, skylight = load_cg()
    config = ctypes.c_void_p()
    if cg.CGBeginDisplayConfiguration(ctypes.byref(config)) != 0:
        sys.exit("CGBeginDisplayConfiguration failed")
    err = skylight.CGSConfigureDisplayEnabled(config, display_id, enabled)
    if err != 0:
        cg.CGCancelDisplayConfiguration(config)
        sys.exit(f"CGSConfigureDisplayEnabled failed: {err}")
    err = cg.CGCompleteDisplayConfiguration(config, 1)  # kCGConfigureForSession
    if err != 0:
        sys.exit(f"CGCompleteDisplayConfiguration failed: {err}")


# ---------------------------------------------------------------------------
# Watcher side: never touches CoreGraphics directly.
# ---------------------------------------------------------------------------

def run_child(*args):
    try:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), *args],
                           capture_output=True, text=True, timeout=CHILD_TIMEOUT)
    except subprocess.TimeoutExpired:
        log(f"Child {args} timed out")
        return None
    if r.returncode != 0:
        log(f"Child {args} failed: {r.stderr.strip()}")
        return None
    return r.stdout


def query():
    out = run_child("--query")
    if not out:
        return None
    try:
        snap = json.loads(out)
    except ValueError:
        log(f"Bad query output: {out!r}")
        return None
    if "error" in snap:
        log(f"Query error: {snap['error']}")
        return None
    return snap


def load_cache():
    try:
        with open(CACHE_FILE) as f:
            data = json.load(f)
        return data.get("builtin_id"), set(data.get("trusted_externals", []))
    except (OSError, ValueError):
        return None, set()


def save_cache(builtin_id, trusted):
    try:
        os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
        with open(CACHE_FILE, "w") as f:
            json.dump({"builtin_id": builtin_id, "trusted_externals": sorted(trusted)}, f)
    except OSError as e:
        log(f"Could not save cache: {e}")


def watch():
    builtin_id, trusted = load_cache()
    pending, streak = None, 0
    learn_streak = {}
    last_summary = None
    last_heartbeat = 0
    log(f"Watcher started | builtin_id={builtin_id} | trusted={sorted(trusted)}")

    while True:
        snap = query()
        if snap is None:
            time.sleep(POLL_SECONDS)
            continue
        online, active = snap["online"], snap["active"]

        for d in online:
            if d["builtin"] and d["id"] != builtin_id:
                builtin_id = d["id"]
                save_cache(builtin_id, trusted)
                log(f"Built-in display ID: {builtin_id}")

        if builtin_id is None:
            log("Built-in display not found yet; waiting.")
            time.sleep(POLL_SECONDS * 5)
            continue

        builtin_active = builtin_id in active
        externals = [d for d in online if not d["builtin"] and d["id"] != builtin_id]

        # Trust externals seen for a few checks while the built-in screen is on.
        if builtin_active:
            fps = {d["fp"] for d in externals}
            learn_streak = {fp: learn_streak.get(fp, 0) + 1 for fp in fps}
            for fp, n in learn_streak.items():
                if n >= STABLE_CHECKS and fp not in trusted:
                    trusted.add(fp)
                    save_cache(builtin_id, trusted)
                    log(f"Trusted external display: {fp}")
        else:
            learn_streak = {}

        external_present = any(d["fp"] in trusted for d in externals)
        want_builtin_on = not external_present

        summary = (tuple(d["id"] for d in online), tuple(active))
        if summary != last_summary:
            details = ", ".join(
                f"{d['id']}(fp={d['fp']}, trusted={d['fp'] in trusted}, "
                f"active={d['id'] in active}, asleep={d['asleep']})"
                for d in externals) or "none"
            log(f"Externals: [{details}] | builtin_active={builtin_active} "
                f"| external_present={external_present}")
            last_summary = summary

        if time.monotonic() - last_heartbeat >= 300:
            log(f"Heartbeat | online={[d['id'] for d in online]} | active={active}")
            last_heartbeat = time.monotonic()

        # Debounce: monitors flicker on/off while waking or switching inputs
        if want_builtin_on == pending:
            streak += 1
        else:
            pending, streak = want_builtin_on, 1

        if streak >= STABLE_CHECKS and want_builtin_on != builtin_active:
            if want_builtin_on:
                log("No real external display -> enabling built-in display")
            else:
                log("External display detected -> disabling built-in display")
            run_child("--set", str(builtin_id), "1" if want_builtin_on else "0")
            streak = 0  # give macOS a moment before re-checking

        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    try:
        if len(sys.argv) >= 2 and sys.argv[1] == "--query":
            child_query()
        elif len(sys.argv) >= 4 and sys.argv[1] == "--set":
            child_set(int(sys.argv[2]), sys.argv[3] == "1")
        else:
            watch()
    except KeyboardInterrupt:
        sys.exit(0)

"""Save Discord's desktop notifications, and its sounds that came without one."""
import fcntl
import json
import os
import re
import subprocess
import sys
import threading
import time
import unicodedata

from .store import Store, data_dir

MATCH = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
# Discord's own builds all contain "discord". The rest are third-party clients.
CLIENTS = ("discord", "vesktop", "legcord", "armcord", "webcord", "equibop", "goofcord")


# Longer sounds are calls, streams and videos.
LONGEST_SOUND = 10
EVENT = re.compile(r"Event '(new|remove)' on sink-input #(\d+)")


def is_discord(*names):
    return any(client in " ".join(names).lower() for client in CLIENTS)


def clean(text):
    """Collapse whitespace and drop control characters, which could upset a terminal."""
    return "".join(c for c in " ".join(text.split()) if unicodedata.category(c) != "Cc")


def parse(line):
    """Return (app, title, body) for a Discord notification, otherwise None."""
    try:
        data = json.loads(line)["payload"]["data"]
        app, title, body = data[0], data[3], data[4]
        entry = data[6].get("desktop-entry", {}).get("data", "")
        if not is_discord(app, entry):
            return None
        return clean(app or entry), clean(title), clean(body)
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        return None


def stream_app(index):
    """Return the name of the Discord client that owns an audio stream, or None."""
    result = subprocess.run(["pactl", "--format=json", "list", "sink-inputs"],
                            capture_output=True, text=True, errors="replace")
    try:
        for stream in json.loads(result.stdout):
            if stream["index"] == index:
                props = stream["properties"]
                name = props.get("application.name", "")
                binary = props.get("application.process.binary", "")
                return clean(binary or name) if is_discord(name, binary) else None
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    return None


def watch_sounds():
    """Save short Discord sounds that no popup explains. Runs in its own thread."""
    store = Store()
    env = {**os.environ, "LC_ALL": "C"}
    while True:
        playing = {}
        try:
            events = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE,
                                      text=True, env=env)
        except FileNotFoundError:
            print("pactl was not found, so sounds are not tracked.", file=sys.stderr)
            return
        for line in events.stdout:
            event = EVENT.match(line)
            if not event:
                continue
            index = int(event[2])
            if event[1] == "new":
                start = time.time()
                app = stream_app(index)
                if app:
                    playing[index] = app, start
            elif index in playing:
                app, start = playing.pop(index)
                end = time.time()
                if end - start <= LONGEST_SOUND:
                    # A popup can arrive just after its sound.
                    time.sleep(1)
                    store.add_sound(app, start, end)
        events.wait()
        time.sleep(5)  # The sound server restarted.


def lock():
    """Return an open lock file, or None if a recorder is already running."""
    data_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = open(data_dir() / "recorder.lock", "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle
    except OSError:
        handle.close()
        return None


def running():
    handle = lock()
    if handle is None:
        return True
    handle.close()
    return False


def record():
    held = lock()
    if held is None:
        print("The recorder is already running.", file=sys.stderr)
        return 1
    store = Store()
    threading.Thread(target=watch_sounds, daemon=True).start()
    try:
        monitor = subprocess.Popen(
            ["busctl", "--user", "--json=short", "--match", MATCH, "monitor"],
            stdout=subprocess.PIPE, text=True, errors="replace")
    except FileNotFoundError:
        print("busctl was not found. WhoPinged needs systemd.", file=sys.stderr)
        return 1
    try:
        for line in monitor.stdout:
            ping = parse(line)
            if ping:
                store.add(*ping)
    except KeyboardInterrupt:
        return 0
    finally:
        monitor.terminate()
        monitor.wait()
    print("The notification monitor stopped.", file=sys.stderr)
    return 1

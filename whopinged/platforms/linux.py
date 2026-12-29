"""Linux: the desktop notification bus, and PipeWire or PulseAudio."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from . import clean, is_discord

MATCH = "type='method_call',interface='org.freedesktop.Notifications',member='Notify'"
EVENT = re.compile(r"Event '(new|remove)' on sink-input #(\d+)")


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


def popups():
    try:
        monitor = subprocess.Popen(
            ["busctl", "--user", "--json=short", "--match", MATCH, "monitor"],
            stdout=subprocess.PIPE, text=True, errors="replace")
    except FileNotFoundError:
        print("busctl was not found. WhoPinged needs systemd on Linux.", file=sys.stderr)
        return
    try:
        for line in monitor.stdout:
            ping = parse(line)
            if ping:
                yield *ping, time.time()
    finally:
        monitor.terminate()
        monitor.wait()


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


def sounds():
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
                yield *playing.pop(index), time.time()
        events.wait()
        time.sleep(5)  # The sound server restarted.


def obs_running():
    for comm in Path("/proc").glob("[0-9]*/comm"):
        try:
            if comm.read_text().strip() == "obs":
                return True
        except OSError:
            pass
    return False


def open_settings():
    """Linux needs no permission."""

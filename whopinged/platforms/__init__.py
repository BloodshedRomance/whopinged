"""One module per operating system. Each provides:

popups()         yield (app, title, body, time) for each new notification from Discord,
                 or raise NoAccess
sounds()         yield (app, start, end) for each sound Discord finished playing
obs_running()    whether OBS is open
open_settings()  open the system page that grants access to notifications
"""
import os
import sys
import time
import unicodedata

# Discord's own builds all contain "discord". The rest are third-party clients.
CLIENTS = ("discord", "vesktop", "legcord", "armcord", "webcord", "equibop", "goofcord")
EXTRA = tuple(c.lower() for c in os.environ.get("WHOPINGED_CLIENTS", "").split(",") if c)


class NoAccess(Exception):
    """The system refused access to notifications."""


def is_discord(*names):
    text = " ".join(n for n in names if n).lower()
    return any(client in text for client in CLIENTS + EXTRA)


def clean(text):
    """Collapse whitespace and drop control characters, which could upset a terminal."""
    return "".join(c for c in " ".join(text.split()) if unicodedata.category(c) != "Cc")


def poll_sounds(playing, interval=0.15):
    """Turn repeated playing() snapshots, sets of app names, into (app, start, end)."""
    started = {}
    while True:
        now = time.time()
        current = playing()
        for app in current - started.keys():
            started[app] = now
        for app in started.keys() - current:
            yield app, started.pop(app), now
        time.sleep(interval)


if sys.platform == "win32":
    from . import windows as backend
elif sys.platform == "darwin":
    from . import macos as backend
else:
    from . import linux as backend

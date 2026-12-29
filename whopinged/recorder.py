"""Save Discord's notifications, and its sounds that came without one."""
import os
import sys
import threading
import time

from . import discord
from .platforms import NoAccess, backend, clean
from .store import Store, data_dir

# Longer sounds are calls, streams and videos.
LONGEST_SOUND = 10


def lock():
    """Return an open lock file, or None if a recorder is already running."""
    data_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
    handle = open(data_dir() / "recorder.lock", "w")
    try:
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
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


def watch_sounds():
    """Runs in its own thread."""
    store = Store()
    for app, start, end in backend.sounds():
        if end - start <= LONGEST_SOUND:
            time.sleep(1)  # The popup can arrive just after its sound.
            store.add_sound(app, start, end)


def watch_discord():
    """Add server names while Discord is connected. Runs in its own thread."""
    store = Store()
    store.set("discord", "")
    while True:
        wait = 5
        try:
            for ping in discord.notifications():
                if ping is None:
                    store.set("discord", "connected")
                else:
                    title, body, server, link = ping
                    store.add("discord", clean(title), clean(body), server=clean(server),
                              source="discord", link=link)
            store.set("discord", "")
        except discord.Refused as error:
            store.set("discord", f"refused: {error}")
            wait = 60
        except discord.DiscordError as error:
            store.set("discord", f"waiting: {error}")
        time.sleep(wait)


def record():
    held = lock()
    if held is None:
        print("The recorder is already running.", file=sys.stderr)
        return 1
    store = Store()
    store.set("access", "")
    threading.Thread(target=watch_sounds, daemon=True).start()
    threading.Thread(target=watch_discord, daemon=True).start()
    try:
        while True:
            try:
                for ping in backend.popups():
                    if store.get("access"):
                        store.set("access", "")
                    if ping:
                        store.add(*ping)
                print("The notification monitor stopped.", file=sys.stderr)
                return 1
            except NoAccess as error:
                if not store.get("access"):
                    print(f"No access to notifications: {error}", file=sys.stderr)
                store.set("access", str(error) or "denied")
                time.sleep(5)
    except KeyboardInterrupt:
        return 0

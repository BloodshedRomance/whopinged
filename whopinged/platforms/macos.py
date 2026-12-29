"""macOS: Notification Center's database, and Core Audio.

Apple has no public way to read another app's notifications. The database is
undocumented and protected, so the user has to grant Full Disk Access.
"""
import ctypes
import plistlib
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

from . import NoAccess, clean, is_discord, poll_sounds

APPLE_EPOCH = 978307200  # 2001-01-01 in Unix time
SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"


def database():
    # macOS 15 moved the database into a group container.
    new = Path.home() / "Library/Group Containers/group.com.apple.usernoted/db2/db"
    if int(subprocess.run(["sw_vers", "-productVersion"], capture_output=True,
                          text=True).stdout.split(".")[0]) >= 15:
        return new
    base = subprocess.run(["getconf", "DARWIN_USER_DIR"], capture_output=True, text=True)
    return Path(base.stdout.strip()) / "com.apple.notificationcenter/db2/db"


def parse(identifier, data):
    """Return (app, title, body) for a Discord notification, otherwise None."""
    if not is_discord(identifier):
        return None
    try:
        request = plistlib.loads(data)["req"]
        title, subtitle, body = (
            clean(v) if isinstance(v := request.get(k), str) else "" for k in ("titl", "subt", "body"))
    except (plistlib.InvalidFileException, ValueError, KeyError, TypeError, AttributeError):
        return None
    return clean(identifier), title or subtitle, body


def read(path, after):
    """Return (highest record id, new rows). With after=None, only find the id."""
    try:
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=5)) as db:
            last = db.execute("SELECT COALESCE(MAX(rec_id), 0) FROM record").fetchone()[0]
            if after is None or last <= after:
                return last, []
            return last, db.execute(
                "SELECT app.identifier, record.data, record.delivered_date FROM record"
                " JOIN app ON app.app_id = record.app_id WHERE rec_id > ? AND rec_id <= ?"
                " ORDER BY rec_id", (after, last)).fetchall()
    except sqlite3.Error as error:
        raise NoAccess(str(error)) from error


last = None  # The newest record seen. Kept when reading fails, so no ping is skipped.


def popups():
    global last
    path = database()
    if last is None:
        last = read(path, None)[0]
    while True:
        yield None  # Reading works.
        time.sleep(0.5)
        last, rows = read(path, last)
        for identifier, data, delivered in rows:
            ping = parse(identifier, data)
            if ping:
                yield *ping, delivered + APPLE_EPOCH if delivered else time.time()


class Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32),
                ("element", ctypes.c_uint32)]


def code(text):
    return int.from_bytes(text.encode(), "big")


class CoreAudio:
    """The few Core Audio calls that say which apps are playing sound."""

    def __init__(self):
        frameworks = "/System/Library/Frameworks/{0}.framework/{0}"
        self.audio = ctypes.CDLL(frameworks.format("CoreAudio"))
        self.cf = ctypes.CDLL(frameworks.format("CoreFoundation"))
        size = ctypes.POINTER(ctypes.c_uint32)
        address = ctypes.POINTER(Address)
        self.audio.AudioObjectGetPropertyDataSize.argtypes = [
            ctypes.c_uint32, address, ctypes.c_uint32, ctypes.c_void_p, size]
        self.audio.AudioObjectGetPropertyData.argtypes = [
            ctypes.c_uint32, address, ctypes.c_uint32, ctypes.c_void_p, size, ctypes.c_void_p]
        self.system = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
        self.system.proc_name.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        self.cf.CFStringGetCString.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32]
        self.cf.CFStringGetCString.restype = ctypes.c_bool
        self.cf.CFRelease.argtypes = [ctypes.c_void_p]
        self.cf.CFRelease.restype = None

    def get(self, item, selector, value):
        address = Address(code(selector), code("glob"), 0)
        size = ctypes.c_uint32(ctypes.sizeof(value))
        status = self.audio.AudioObjectGetPropertyData(
            item, address, 0, None, size, ctypes.byref(value))
        return None if status else size.value

    def processes(self):
        """Return the audio process ids, or None before macOS 14.4."""
        address, size = Address(code("prs#"), code("glob"), 0), ctypes.c_uint32()
        if self.audio.AudioObjectGetPropertyDataSize(1, address, 0, None, size):
            return None
        items = (ctypes.c_uint32 * (size.value // 4 + 8))()
        used = self.get(1, "prs#", items)
        return [] if used is None else list(items[:used // 4])

    def name(self, item):
        """The bundle id, or the process name for programs without one."""
        ref = ctypes.c_void_p()
        if self.get(item, "pbid", ref) is None or not ref.value:
            return self.process_name(item)
        text = ctypes.create_string_buffer(512)
        ok = self.cf.CFStringGetCString(ref, text, len(text), 0x08000100)  # UTF-8
        self.cf.CFRelease(ref)
        return (text.value.decode(errors="replace") if ok else "") or self.process_name(item)

    def process_name(self, item):
        pid, text = ctypes.c_int(), ctypes.create_string_buffer(256)
        if self.get(item, "ppid", pid) is None:
            return ""
        self.system.proc_name(pid.value, text, len(text))
        return text.value.decode(errors="replace")

    def is_playing(self, item):
        value = ctypes.c_uint32()
        return self.get(item, "piro", value) is not None and bool(value.value)

    def playing(self):
        names = (self.name(item) for item in self.processes() or [] if self.is_playing(item))
        return {clean(name) for name in names if is_discord(name)}


def sounds():
    audio = CoreAudio()
    if audio.processes() is None:
        print("Sounds are only tracked on macOS 14.4 and newer.", file=sys.stderr)
        return
    yield from poll_sounds(audio.playing)


def obs_running():
    return subprocess.run(["pgrep", "-x", "OBS"], stdout=subprocess.DEVNULL).returncode == 0


def open_settings():
    subprocess.run(["open", SETTINGS])

"""Start WhoPinged at login, and on Linux install the recorder service."""
import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

UNIT = "whopinged.service"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
AGENT = Path.home() / "Library/LaunchAgents/io.github.bloodshedromance.whopinged.plist"


def command(*args):
    """The command that runs this copy of WhoPinged."""
    if getattr(sys, "frozen", False):
        program = Path(sys.executable)
        return [str(program.with_name("WhoPinged" + program.suffix)), *args]
    return [sys.executable, "-m", "whopinged", *args]


# Windows and macOS: the tray app runs the recorder, so only the app starts at login.

def at_login():
    if sys.platform == "darwin":
        return AGENT.exists()
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.QueryValueEx(key, "WhoPinged")
        return True
    except OSError:
        return False


def set_at_login(on):
    args = command("gui", "--tray")
    if sys.platform == "darwin":
        if not on:
            AGENT.unlink(missing_ok=True)
            return
        if "/AppTranslocation/" in args[0]:
            raise OSError("Move WhoPinged to your Applications folder first, then open it again.")
        AGENT.parent.mkdir(parents=True, exist_ok=True)
        AGENT.write_bytes(plistlib.dumps(
            {"Label": AGENT.stem, "ProgramArguments": args, "RunAtLoad": True}))
        return
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, "WhoPinged", 0, winreg.REG_SZ, subprocess.list2cmdline(args))
        elif at_login():
            winreg.DeleteValue(key, "WhoPinged")


# Linux

def paths():
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    return {
        "unit": config / "systemd/user" / UNIT,
        "menu": data / "applications/whopinged.desktop",
        "autostart": config / "autostart/whopinged.desktop",
        "icon": data / "icons/hicolor/scalable/apps/whopinged.svg",
    }


def systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args]).returncode


def quoted(*args):
    program, *rest = command(*args)
    return " ".join([f'"{program}"', *rest])


def desktop_entry(*args):
    return ("[Desktop Entry]\nType=Application\nName=WhoPinged\n"
            "Comment=See where Discord notifications came from\n"
            f"Exec={quoted(*args)}\n"
            "Icon=whopinged\nTerminal=false\nCategories=Utility;\n"
            "Keywords=discord;notification;ping;history;\nStartupWMClass=whopinged\n")


def install():
    if not sys.platform.startswith("linux"):
        set_at_login(True)
        print("WhoPinged will start when you log in. Open it now to start recording.")
        return 0
    p = paths()
    for path in p.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("icon.svg"), p["icon"])
    p["menu"].write_text(desktop_entry("gui"))
    p["autostart"].write_text(desktop_entry("gui", "--tray"))
    p["unit"].write_text(
        "[Unit]\nDescription=WhoPinged notification recorder\n\n"
        f"[Service]\nExecStart={quoted('record')}\n"
        "Restart=always\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n")
    if systemctl("daemon-reload") or systemctl("enable", UNIT) or systemctl("restart", UNIT):
        print("Could not start the recorder service.", file=sys.stderr)
        return 1
    print("WhoPinged is recording, and starts when you log in.")
    return 0


def remove():
    if not sys.platform.startswith("linux"):
        set_at_login(False)
        print("WhoPinged will no longer start when you log in. Your history was kept.")
        return 0
    systemctl("disable", "--now", UNIT)
    for path in paths().values():
        path.unlink(missing_ok=True)
    systemctl("daemon-reload")
    print("Removed the recorder and menu entries. Your history was kept.")
    return 0

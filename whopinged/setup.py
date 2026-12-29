"""Install or remove the background recorder and the menu entries."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

UNIT = "whopinged.service"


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


def desktop_entry(args):
    return ("[Desktop Entry]\nType=Application\nName=WhoPinged\n"
            "Comment=See where Discord notifications came from\n"
            f'Exec="{sys.executable}" -m whopinged {args}\n'
            "Icon=whopinged\nTerminal=false\nCategories=Utility;\n"
            "Keywords=discord;notification;ping;history;\nStartupWMClass=whopinged\n")


def install():
    p = paths()
    for path in p.values():
        path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(Path(__file__).with_name("icon.svg"), p["icon"])
    p["menu"].write_text(desktop_entry("gui"))
    p["autostart"].write_text(desktop_entry("gui --tray"))
    p["unit"].write_text(
        "[Unit]\nDescription=WhoPinged notification recorder\n\n"
        f'[Service]\nExecStart="{sys.executable}" -m whopinged record\n'
        "Restart=always\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n")
    if systemctl("daemon-reload") or systemctl("enable", UNIT) or systemctl("restart", UNIT):
        print("Could not start the recorder service.", file=sys.stderr)
        return 1
    print("WhoPinged is recording, and starts when you log in.")
    return 0


def remove():
    systemctl("disable", "--now", UNIT)
    for path in paths().values():
        path.unlink(missing_ok=True)
    systemctl("daemon-reload")
    print("Removed the recorder and menu entries. Your history was kept.")
    return 0

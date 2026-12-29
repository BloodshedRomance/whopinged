"""Save pictures of the window with made-up pings: python tests/screenshots.py FOLDER"""
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ["WHOPINGED_DATA"] = tempfile.mkdtemp()
from PySide6.QtGui import QColor, QPalette  # noqa: E402
from PySide6.QtWidgets import QApplication, QInputDialog, QStyleFactory  # noqa: E402

from whopinged import gui  # noqa: E402
from whopinged.store import Store  # noqa: E402

PINGS = [
    "Maple (#general, Text Channels)", "Orbit (#raid-planning, Games)",
    "Orbit (#raid-planning, Games)", "Juniper", "Pixel (#memes, Off Topic)",
    "Maple (#raid-planning, Games)", None, "Juniper", "Comet (#raid-planning, Games)",
    "Pixel (#general, Text Channels)", "Orbit (#raid-planning, Games)"]

folder = Path(sys.argv[1])
folder.mkdir(parents=True, exist_ok=True)
gui.recorder.running = lambda: True
gui.backend.obs_running = lambda: False
gui.discord.load = lambda: None
app = QApplication(sys.argv[:1])
if sys.platform == "linux":  # For the README. Other systems show their own look.
    app.setStyle("Breeze" if "Breeze" in QStyleFactory.keys() else "Fusion")
    dark = QPalette(QColor("#2b2d31"), QColor("#1e1f22"))
    for role, color in {"Base": "#1e1f22", "AlternateBase": "#26282c", "Text": "#e3e5e8",
                        "WindowText": "#e3e5e8", "ButtonText": "#e3e5e8", "Button": "#383a40",
                        "PlaceholderText": "#949ba4", "Highlight": "#7b2fbe", "Link": "#c39bf0",
                        "HighlightedText": "#ffffff"}.items():
        dark.setColor(getattr(QPalette, role), QColor(color))
    app.setPalette(dark)
store = Store()


def save(window, name):
    app.processEvents()
    window.grab().save(str(folder / f"{name}.png"))


window = gui.Window(store)
window.resize(820, 440)
window.show()
save(window, "empty")


def show(dialog):
    dialog.show()
    save(dialog, "connect")
    return 0


QInputDialog.exec = show
window.link_clicked()
gui.discord.load = lambda: {}  # Connected, so that server names make sense.
window.check()
for i, title in enumerate(PINGS):
    at = time.time() - 47 * (len(PINGS) - i)
    if title:
        server = "" if "#" not in title else "Study Hall" if "Text" in title else "Raid Night"
        store.add("discord", title, when=at, server=server, source="discord")
    else:
        store.add_sound("Discord", at, at + 1)
window.new_after = 6
window.reload()
save(window, "new")
window.tabs.setCurrentIndex(1)
save(window, "history")
window.tabs.setCurrentIndex(2)
save(window, "noisiest")

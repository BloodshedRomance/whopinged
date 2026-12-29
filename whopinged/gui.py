"""The WhoPinged window and tray icon."""
import getpass
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QProcess, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QColor, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QStackedWidget, QSystemTrayIcon,
    QTabBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import recorder, setup
from .alerts import Alerts
from .cli import where
from .platforms import backend
from .store import DM, Store

ICON = str(Path(__file__).with_name("icon.png"))
RANGES = [("Last hour", 3600), ("Last 24 hours", 86400), ("Last 7 days", 604800), ("All time", 0)]
SOCKET = f"whopinged-{getpass.getuser()}"
LINUX = sys.platform.startswith("linux")
MAC = sys.platform == "darwin"


def when(stamp):
    then = time.localtime(stamp)
    today = then[:3] == time.localtime()[:3]
    return time.strftime("%X" if today else "%x %X", then)


def badge(count):
    """The app icon, with the number of new pings on it."""
    icon = QIcon(ICON)
    if not count:
        return icon
    pixmap = icon.pixmap(64, 64)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(Qt.NoPen)
    painter.setBrush(QColor("#c62828"))
    box = QRectF(12, 26, 52, 38)
    painter.drawRoundedRect(box, 14, 14)
    font = painter.font()
    font.setPixelSize(30)
    font.setBold(True)
    painter.setFont(font)
    painter.setPen(QColor("white"))
    painter.drawText(box, Qt.AlignCenter, str(count) if count < 100 else "99+")
    painter.end()
    return QIcon(pixmap)


def table(headers, stretch):
    view = QTableWidget(0, len(headers))
    view.setHorizontalHeaderLabels(headers)
    view.verticalHeader().hide()
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setAlternatingRowColors(True)
    view.setShowGrid(False)
    header = view.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    header.setHighlightSections(False)
    header.setMinimumSectionSize(90)
    header.setSectionResizeMode(QHeaderView.ResizeToContents)
    header.setSectionResizeMode(stretch, QHeaderView.Stretch)
    return view


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.last = -1
        self.new_after = int(store.get("seen", "0"))
        self.alerts = Alerts()
        self.alerted = store.last_id()
        self.setWindowTitle("WhoPinged")
        self.resize(860, 560)

        self.notice = QLabel(wordWrap=True)
        self.notice_button = QPushButton()
        self.notice_button.clicked.connect(self.notice_clicked)
        self.notice_box = QWidget()
        row = QHBoxLayout(self.notice_box)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.notice, 1)
        row.addWidget(self.notice_button)

        self.search = QLineEdit(placeholderText="Search people and channels")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.reload)
        self.range = QComboBox()
        for name, seconds in RANGES:
            self.range.addItem(name, seconds)
        self.range.setCurrentIndex(1)
        self.range.currentIndexChanged.connect(self.reload)
        filters = QHBoxLayout()
        filters.addWidget(self.search, 1)
        filters.addWidget(self.range)

        self.history = table(["Time", "Channel", "From", "Message"], 2)
        places = ["Channel or conversation", "Category", "Last ping"]
        self.new = table(["New", *places], 1)
        self.top = table(["Pings", *places], 1)
        for view in (self.new, self.top):
            view.cellDoubleClicked.connect(self.show_place)
        # A QTabWidget draws a box that cuts through the tab buttons on a Mac.
        self.tabs = QTabBar()
        self.tabs.setDrawBase(False)
        self.tabs.setExpanding(False)
        self.pages = QStackedWidget()
        for name, page in (("New", self.new), ("History", self.history),
                           ("Noisiest", self.top)):
            self.tabs.addTab(name)
            self.pages.addWidget(page)
        self.tabs.currentChanged.connect(self.pages.setCurrentIndex)

        self.save_text = QCheckBox("Save message text")
        self.save_text.setToolTip("Off by default. Text is stored only on this computer.")
        self.save_text.setChecked(store.get("save_text") == "1")
        self.save_text.toggled.connect(self.toggle_text)
        self.alert = QCheckBox("One alert per conversation")
        self.alert.setToolTip(
            "Shows one alert when a channel or person starts messaging, then counts quietly until "
            "10 minutes pass without a ping. Turn off Discord's message sound to go with it.")
        self.alert.setChecked(store.get("alerts") == "1")
        self.alert.toggled.connect(lambda on: self.store.set("alerts", "1" if on else "0"))
        self.login = QCheckBox("Start when I log in")
        self.login.setVisible(not LINUX)  # On Linux, "whopinged setup" does this.
        if not LINUX:
            self.login.setChecked(setup.at_login())
        self.login.toggled.connect(self.toggle_login)
        self.status = QLabel()
        clear = QPushButton("Clear history…")
        clear.clicked.connect(self.clear)
        bottom = QHBoxLayout()
        bottom.addWidget(self.save_text)
        bottom.addWidget(self.alert)
        bottom.addWidget(self.login)
        bottom.addStretch()
        bottom.addWidget(self.status)
        bottom.addWidget(clear)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addWidget(self.notice_box)
        layout.addLayout(filters)
        layout.addWidget(self.tabs, 0, Qt.AlignHCenter if MAC else Qt.AlignLeft)
        layout.addWidget(self.pages, 1)
        layout.addLayout(bottom)
        self.setCentralWidget(body)

        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(badge(0), self)
            self.menu = QMenu()
            self.menu.aboutToShow.connect(self.fill_menu)
            self.fill_menu()
            self.tray.setContextMenu(self.menu)
            self.tray.activated.connect(self.tray_clicked)
            self.tray.messageClicked.connect(self.present)
            self.tray.show()

        # Linux has a recorder service. Elsewhere this app runs the recorder.
        self.process = QProcess(self)
        self.process.setStandardOutputFile(QProcess.nullDevice())
        self.process.setStandardErrorFile(QProcess.nullDevice())
        QApplication.instance().aboutToQuit.connect(self.stop_recorder)
        if not LINUX:
            self.start_recorder()

        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.checks = QTimer(self, interval=10000)
        self.checks.timeout.connect(self.check)
        self.checks.start()
        QTimer.singleShot(0 if LINUX else 2000, self.check)
        self.notice_box.hide()
        self.poll()

    # Updates

    def poll(self):
        last = self.store.last_id()
        if last != self.last:
            self.last = last
            self.reload()
            self.send_alerts()
        if self.isActiveWindow() and int(self.store.get("seen", "0")) != last:
            self.store.mark_seen()
        self.update_tray()

    def send_alerts(self):
        pings = self.store.pings(after=self.alerted)
        if not pings:
            return
        self.alerted = pings[0]["id"]
        starts = self.alerts.new_conversations(reversed(pings))
        if starts and self.tray and self.alert.isChecked() and not self.isActiveWindow():
            text = "\n".join(f"{p['sender']} in {where(p)}" if p["channel"] else p["sender"]
                             for p in starts[:5])
            if len(starts) > 5:
                text += f"\nand {len(starts) - 5} more"
            self.tray.showMessage("New messages", text, QIcon(ICON))
            QApplication.beep()

    def update_tray(self):
        if self.tray:
            count = self.store.unseen()
            if count != getattr(self, "shown_count", None):
                self.shown_count = count
                self.tray.setIcon(badge(count))
                self.tray.setToolTip(f"WhoPinged: {count} new" if count else "WhoPinged")

    def reload(self):
        seconds = self.range.currentData()
        since = time.time() - seconds if seconds else 0
        words = self.search.text()
        pings = self.store.pings(words, since)
        self.history.setColumnHidden(3, not any(p["body"] for p in pings))
        self.history.setRowCount(len(pings))
        for r, ping in enumerate(pings):
            cells = (when(ping["time"]), where(ping), ping["sender"], ping["body"])
            for c, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if ping["id"] > self.new_after:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                self.history.setItem(r, c, item)
        self.fill_places(self.new, self.store.noisiest(words, after=self.new_after))
        places = self.store.noisiest(words, since)
        self.fill_places(self.top, places)
        total = sum(p["count"] for p in places)
        shown = f" (newest {len(pings)} listed)" if total > len(pings) else ""
        self.status.setText(f"{total} ping{'' if total == 1 else 's'}{shown}")

    def fill_places(self, view, places):
        view.setRowCount(len(places))
        for r, place in enumerate(places):
            kind = place["category"] if place["channel"] or place["sound"] else DM
            for c, text in enumerate((str(place["count"]), place["place"], kind, when(place["last"]))):
                view.setItem(r, c, QTableWidgetItem(text))

    def check(self):
        """Explain why pings can be missing."""
        self.problem = ""
        if not recorder.running():
            self.problem = "recorder"
            self.notice.setText("Not recording. Start the background recorder to track pings.")
            self.notice_button.setText("Start recording")
        elif self.store.get("access"):
            self.problem = "access"
            self.notice.setText(
                "WhoPinged can't read notifications yet. Turn it on under Full Disk Access, then "
                "quit and reopen WhoPinged. macOS has no narrower permission for this." if MAC else
                "WhoPinged can't read notifications yet. In Windows settings, turn on "
                "notification access, including access for apps.")
            self.notice_button.setText("Open settings")
        elif self.store.get("hide_tip") != "1" and self.popups_missing():
            self.problem = "popups"
            self.notice.setText(
                "Discord may be hiding popups, and only a popup says where a ping came from. "
                "Streamer Mode does this, and it can turn itself on when OBS is open. In Discord, "
                "open Settings > Appearance > Streamer Mode and turn off Disable notifications.")
            self.notice_button.setText("Don't show again")
        self.notice_box.setVisible(bool(self.problem))

    def popups_missing(self):
        """Whether Discord seems to be hiding popups. A recent popup proves that it isn't."""
        hour_ago = time.time() - 3600
        popup, sound = self.store.latest(sound=False), self.store.latest(sound=True)
        return sound > max(popup, hour_ago) or (popup < hour_ago and backend.obs_running())

    # Actions

    def notice_clicked(self):
        if self.problem == "access":
            backend.open_settings()
        elif self.problem == "recorder" and not LINUX:
            self.start_recorder()
            QTimer.singleShot(2000, self.check)
        elif self.problem == "recorder":
            result = subprocess.run(setup.command("setup"),
                                    capture_output=True, text=True)
            if result.returncode:
                QMessageBox.warning(self, "WhoPinged", result.stderr or "Could not start recording.")
            QTimer.singleShot(1500, self.check)
        else:
            self.store.set("hide_tip", "1")
            self.check()

    def start_recorder(self):
        if self.process.state() == QProcess.NotRunning and not recorder.running():
            program, *args = setup.command("record")
            self.process.start(program, args)
            self.process.waitForStarted(5000)

    def stop_recorder(self):
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(3000)

    def toggle_login(self, on):
        try:
            setup.set_at_login(on)
        except OSError as error:
            QMessageBox.warning(self, "WhoPinged", str(error))
            self.login.blockSignals(True)
            self.login.setChecked(not on)
            self.login.blockSignals(False)

    def show_place(self, row, _column):
        place = self.sender().item(row, 1).text()
        self.search.setText(place)
        self.tabs.setCurrentIndex(1)

    def toggle_text(self, on):
        self.store.set("save_text", "1" if on else "0")
        if not on and any(p["body"] for p in self.store.pings(limit=-1)):
            if self.confirm("Also delete the message text saved so far?"):
                self.store.forget_text()
                self.reload()

    def clear(self):
        if self.confirm("Delete the whole ping history? This can't be undone."):
            self.store.clear()
            self.reload()

    def confirm(self, question):
        return QMessageBox.question(self, "WhoPinged", question) == QMessageBox.Yes

    # Window and tray

    def fill_menu(self):
        self.menu.clear()
        pings = self.store.pings(limit=8)
        for ping in pings:
            text = f"{when(ping['time'])}  {where(ping)}  {ping['sender']}"
            if len(text) > 80:
                text = text[:79] + "…"
            self.menu.addAction(text.replace("&", "&&"), self.present)
        if not pings:
            self.menu.addAction("No pings yet").setEnabled(False)
        self.menu.addSeparator()
        self.menu.addAction("Open WhoPinged", self.present)
        quit_action = QAction("Quit", self.menu)
        quit_action.triggered.connect(QApplication.quit)
        self.menu.addAction(quit_action)

    def tray_clicked(self, reason):
        if reason == QSystemTrayIcon.Trigger and not MAC:  # A Mac click opens the menu.
            self.hide() if self.isActiveWindow() else self.present()

    def present(self):
        # Pings that arrived since the window was last used are shown in bold.
        self.new_after = int(self.store.get("seen", "0"))
        self.reload()
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        if self.tray:
            event.ignore()
            self.hide()
        else:
            event.accept()
            QApplication.quit()


def run(tray=False):
    app = QApplication(sys.argv[:1])
    app.setApplicationName("WhoPinged")
    app.setDesktopFileName("whopinged")
    app.setWindowIcon(QIcon(ICON))
    app.setQuitOnLastWindowClosed(False)

    # A second launch shows the window that is already open.
    client = QLocalSocket()
    client.connectToServer(SOCKET)
    if client.waitForConnected(300):
        if not tray:
            client.write(b"show")
            client.waitForBytesWritten(300)
        return 0
    QLocalServer.removeServer(SOCKET)
    server = QLocalServer()
    server.setSocketOptions(QLocalServer.UserAccessOption)
    server.listen(SOCKET)

    window = Window(Store())

    def connected():
        peer = server.nextPendingConnection()
        peer.readyRead.connect(window.present)
        peer.disconnected.connect(peer.deleteLater)

    server.newConnection.connect(connected)
    if not (tray and window.tray):
        window.present()
    return app.exec()

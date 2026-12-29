"""The WhoPinged window and tray icon."""
import getpass
import html
import json
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QProcess, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QHeaderView,
    QInputDialog,    QLabel, QLineEdit, QMainWindow, QMenu, QMessageBox, QPushButton, QStackedWidget, QSystemTrayIcon,
    QTabBar, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from . import DISCLAIMER, __version__, discord, recorder, setup
from .alerts import Alerts
from .cli import place, where
from .platforms import backend
from .store import DM, Store

GUIDE = "https://github.com/BloodshedRomance/whopinged/blob/main/docs/connect-discord.md"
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


class Cell(QTableWidgetItem):
    """A table cell that sorts by its value, not by the text shown for it."""

    def __init__(self, text, value=None):
        super().__init__(text)
        self.value = text.casefold() if value is None else value

    def __lt__(self, other):
        return self.value < other.value


class Table(QTableWidget):
    """A table that starts sorted by its first column, highest or newest first.

    Columns fit their contents until the user drags one. The last one fills the window.
    """
    WIDEST = 260  # Only for columns that the user hasn't resized.

    def __init__(self, name, headers, store):
        super().__init__(0, len(headers))
        self.store, self.setting = store, f"widths_{name}"
        self.widths = {int(c): w for c, w in json.loads(store.get(self.setting, "{}")).items()}
        self.setHorizontalHeaderLabels(headers)
        self.verticalHeader().hide()
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        header = self.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        header.setHighlightSections(False)
        header.setMinimumSectionSize(50)
        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(True)
        header.sectionResized.connect(self.resized)
        self.sortByColumn(0, Qt.DescendingOrder)
        self.setSortingEnabled(True)

    def last_column(self):
        return max(c for c in range(self.columnCount()) if not self.isColumnHidden(c))

    def resized(self, column, _old, width):
        # The header also reports the changes that fit() and the window make.
        if QApplication.mouseButtons() & Qt.LeftButton and column != self.last_column():
            self.widths[column] = width
            self.store.set(self.setting, json.dumps(self.widths))

    def fit(self):
        for column in range(self.last_column()):
            if not self.isColumnHidden(column):
                fitting = max(self.sizeHintForColumn(column),
                              self.horizontalHeader().sectionSizeHint(column), 90)
                self.setColumnWidth(column, self.widths.get(column, min(fitting, self.WIDEST)))


class Window(QMainWindow):
    def __init__(self, store):
        super().__init__()
        self.store = store
        self.last = None
        self.new_after = int(store.get("seen", "0"))
        self.alerts = Alerts()
        self.alerted = store.last_id()
        self.alert_link = ""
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
        self.link = QPushButton("Connect to Discord…")
        self.link.clicked.connect(self.link_clicked)
        filters.addWidget(self.link)
        self.linking = QProcess(self)
        self.linking.finished.connect(self.link_finished)

        columns = ["Time", "Server", "Channel", "From", "Message"]
        self.new = Table("new", columns, store)
        self.history = Table("history", columns, store)
        self.top = Table("top", ["Pings", "Server", "Channel or conversation", "Last ping"], store)
        self.top.cellDoubleClicked.connect(self.show_place)
        self.open_button = QPushButton("Open message", enabled=False)
        self.open_button.setToolTip("Opens the selected ping's message in Discord. "
                                    "Double-clicking a ping does the same.")
        self.open_button.clicked.connect(self.open_selected)
        for view in (self.new, self.history):
            view.setSelectionMode(QAbstractItemView.SingleSelection)
            view.itemSelectionChanged.connect(self.update_open_button)
            view.cellDoubleClicked.connect(self.open_selected)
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
        self.tabs.currentChanged.connect(self.update_open_button)
        tab_row = QGridLayout()  # Both in one cell, so the button doesn't push the tabs aside.
        tab_row.addWidget(self.tabs, 0, 0, Qt.AlignHCenter if MAC else Qt.AlignLeft)
        tab_row.addWidget(self.open_button, 0, 0, Qt.AlignRight | Qt.AlignVCenter)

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
        layout.addLayout(tab_row)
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
            self.tray.messageClicked.connect(self.alert_clicked)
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
        state = last, self.store.version()
        if state != self.last:
            self.last = state
            self.reload()
        self.send_alerts()
        if self.isActiveWindow() and int(self.store.get("seen", "0")) != last:
            self.store.mark_seen()
        self.update_tray()

    def send_alerts(self):
        # Wait a moment, because the server name can arrive just after the popup.
        pings = [p for p in self.store.pings(after=self.alerted) if p["time"] < time.time() - 1.5]
        if not pings:
            return
        self.alerted = pings[0]["id"]
        starts = self.alerts.new_conversations(reversed(pings))
        if starts and self.tray and self.alert.isChecked() and not self.isActiveWindow():
            text = "\n".join(f"{p['sender']} in {where(p)}" if p["channel"] else p["sender"]
                             for p in starts[:5])
            if len(starts) > 5:
                text += f"\nand {len(starts) - 5} more"
            self.alert_link = starts[0]["link"] if len(starts) == 1 else ""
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
        self.fill_pings(self.new, self.store.pings(words, after=self.new_after))
        self.fill_pings(self.history, pings)
        places = self.store.noisiest(words, since)
        self.fill_places(places)
        total = sum(p["count"] for p in places)
        shown = f" (newest {len(pings)} listed)" if total > len(pings) else ""
        self.status.setText(f"{total} ping{'' if total == 1 else 's'}{shown}")

    def fill_pings(self, view, pings):
        selected = self.selected(view)
        view.setSortingEnabled(False)  # Otherwise rows move while they are filled in.
        view.clearSelection()
        view.setColumnHidden(4, not any(p["body"] for p in pings))
        view.setColumnHidden(1, not any(p["server"] for p in pings))
        view.setRowCount(len(pings))
        for r, ping in enumerate(pings):
            cells = (when(ping["time"]), ping["server"], place(ping), ping["sender"],
                     " ".join(ping["body"].split()))
            for c, text in enumerate(cells):
                item = Cell(text, (ping["time"], ping["id"]) if c == 0 else None)
                if view is self.history and ping["id"] > self.new_after:
                    font = item.font()
                    font.setBold(True)
                    item.setFont(font)
                view.setItem(r, c, item)
            view.item(r, 0).setData(Qt.UserRole, (ping["id"], ping["link"]))
            if ping["body"]:  # Long messages don't fit in the column.
                view.item(r, 4).setToolTip(f"<p>{html.escape(ping['body'])}</p>")
        view.setSortingEnabled(True)
        view.fit()
        if selected:  # New pings move the rows, so find the same ping again.
            for r in range(view.rowCount()):
                if view.item(r, 0).data(Qt.UserRole)[0] == selected[0]:
                    view.selectRow(r)
                    break

    def fill_places(self, places):
        view = self.top
        view.setSortingEnabled(False)
        view.setRowCount(len(places))
        for r, row in enumerate(places):
            direct = not row["channel"] and not row["sound"]
            name = f"{row['place']} ({DM.lower()})" if direct else place(row)
            cells = ((str(row["count"]), row["count"]), (row["server"],), (name,),
                     (when(row["last"]), row["last"]))
            for c, cell in enumerate(cells):
                view.setItem(r, c, Cell(*cell))
            words = "" if row["sound"] else f"{row['server']} {row['place']}".strip()
            view.item(r, 0).setData(Qt.UserRole, words)
        view.setColumnHidden(1, not any(row["server"] for row in places))
        view.setSortingEnabled(True)
        view.fit()

    def check(self):
        """Explain why pings can be missing."""
        self.problem = ""
        connected = discord.load() is not None
        self.link.setText("Disconnect Discord" if connected else "Connect to Discord…")
        self.link.setToolTip("Adds the server name to each ping.")
        if self.linking.state() != QProcess.NotRunning:
            return
        if not recorder.running():
            self.problem = "recorder"
            self.notice.setText("Not recording. Start the background recorder to track pings.")
            self.notice_button.setText("Start recording")
        elif connected and self.store.get("discord").startswith("refused"):
            self.problem = "link"
            self.notice.setText("Discord no longer accepts the connection, so server names are "
                                "missing. Disconnect, then connect again.")
            self.notice_button.setText("Disconnect")
        elif self.store.get("access") and self.store.get("discord") != "connected":
            self.problem = "access"
            self.notice.setText(
                "WhoPinged can't see where pings come from yet. Connect to Discord, or turn on "
                "WhoPinged under Full Disk Access, then quit and reopen it." if MAC else
                "WhoPinged can't see where pings come from yet. Connect to Discord, or turn on "
                "notification access in Windows settings, including access for apps.")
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
        if self.problem == "link":
            self.link_clicked()
        elif self.problem == "access":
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

    def link_clicked(self):
        if self.linking.state() != QProcess.NotRunning:
            self.linking.kill()
            return
        if discord.load() is not None:
            if self.confirm("Disconnect from Discord? New pings won't show the server name."):
                program, *args = setup.command("disconnect")
                self.linking.start(program, args)
            return
        dialog = QInputDialog(self)
        dialog.setWindowTitle("Connect to Discord")
        dialog.setLabelText(
            "This adds the server name to each ping. It takes a free Discord application of your "
            f'own.<br><a href="{GUIDE}">Follow the 2-minute guide</a>, then paste its client ID:'
            f"<br><small>{DISCLAIMER}</small>")
        dialog.findChild(QLabel).setOpenExternalLinks(True)
        dialog.setTextValue(self.store.get("client_id"))
        client_id = dialog.textValue().strip() if dialog.exec() else ""
        if client_id:
            self.store.set("client_id", client_id)
            program, *args = setup.command("connect", client_id)
            self.linking.start(program, args)
            self.link.setText("Cancel")
            self.notice.setText("Look at Discord and click Authorize.")
            self.notice_button.hide()
            self.notice_box.show()

    def link_finished(self, code, _status):
        self.notice_button.show()
        error = bytes(self.linking.readAllStandardError()).decode(errors="replace").strip()
        if code and error:
            QMessageBox.warning(self, "WhoPinged", error)
        self.check()

    @staticmethod
    def selected(view):
        """The (id, link) of the selected ping, or None."""
        rows = view.selectionModel().selectedRows()
        return tuple(view.item(rows[0].row(), 0).data(Qt.UserRole)) if rows else None

    def update_open_button(self):
        view = self.pages.currentWidget()
        self.open_button.setVisible(view is not self.top)
        ping = None if view is self.top else self.selected(view)
        self.open_button.setEnabled(bool(ping and ping[1]))

    def open_selected(self):
        ping = self.selected(self.pages.currentWidget())
        if ping and ping[1]:
            self.open_message(ping[1])
        elif ping:
            QMessageBox.information(
                self, "WhoPinged", "WhoPinged doesn't know which message this was. It can open "
                "pings that arrive while it's connected to Discord.")

    def open_message(self, link):
        if not QDesktopServices.openUrl(QUrl(link, QUrl.StrictMode)):
            QMessageBox.warning(self, "WhoPinged", "Could not open the Discord app.")

    def alert_clicked(self):
        if self.alert_link:
            self.open_message(self.alert_link)
        else:
            self.present()

    def show_place(self, row, _column):
        self.search.setText(self.top.item(row, 0).data(Qt.UserRole))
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
            link = ping["link"]
            self.menu.addAction(text.replace("&", "&&"),
                                (lambda link=link: self.open_message(link)) if link else self.present)
        if not pings:
            self.menu.addAction("No pings yet").setEnabled(False)
        self.menu.addSeparator()
        self.menu.addAction("Open WhoPinged", self.present)
        self.menu.addAction("About WhoPinged", self.about)
        quit_action = QAction("Quit", self.menu)
        quit_action.triggered.connect(QApplication.quit)
        self.menu.addAction(quit_action)

    def about(self):
        home = "https://github.com/BloodshedRomance/whopinged"
        QMessageBox.about(
            self, "About WhoPinged",
            f"<b>WhoPinged {__version__}</b><p>See where Discord notifications came from.</p>"
            f'<p><a href="{home}">{home}</a><br>Free software under the GPL, version 3 or later.</p>'
            f"<p>{DISCLAIMER}</p>")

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

"""SQLite storage shared by the recorder, the window and the command line."""
import os
import re
import sqlite3
import sys
import time
from pathlib import Path

DM = "Direct message"
SOUND = "Sound only"
GROUP = "Group message"
# Discord titles server messages "Name (#channel, Category)" and group messages
# "Name (Group)". It wraps each name in invisible direction marks, U+2068 and U+2069.
MARKED = re.compile("^\u2068(.*)\u2069 \\(\u2068(.*?)\u2069(?:, \u2068(.*)\u2069)?\\)$")
PLAIN = re.compile(r"^(.*) \(#([^,]+?)(?:, (.*))?\)$")
DIRECTION = re.compile("[\u200e\u200f\u202a-\u202e\u2066-\u2069]")


def data_dir():
    if os.environ.get("WHOPINGED_DATA"):
        return Path(os.environ["WHOPINGED_DATA"])
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "WhoPinged"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/WhoPinged"
    base = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share"
    return Path(base) / "whopinged"


def plain(text):
    """Remove invisible characters that change the text direction."""
    return DIRECTION.sub("", text)


def parse_title(title):
    """Return (sender, channel or group, category). The last two are empty for direct messages."""
    marked = MARKED.match(title)
    if marked:
        sender, place, category = (plain(part or "") for part in marked.groups())
        return sender, place, category or ("" if place.startswith("#") else GROUP)
    title = plain(title)
    m = PLAIN.match(title)
    return (m[1], "#" + m[2], m[3] or "") if m else (title, "", "")


class Store:
    def __init__(self, path=None):
        if path is None:
            data_dir().mkdir(parents=True, exist_ok=True, mode=0o700)
            path = data_dir() / "pings.db"
        self.path = Path(path)
        # Create the file privately before SQLite opens it.
        os.close(os.open(self.path, os.O_CREAT | os.O_RDWR, 0o600))
        self.db = sqlite3.connect(self.path, timeout=10)
        self.db.row_factory = sqlite3.Row
        with self.db:
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS pings (id INTEGER PRIMARY KEY AUTOINCREMENT,"
                " time REAL NOT NULL, app TEXT NOT NULL, title TEXT NOT NULL,"
                " sender TEXT NOT NULL, channel TEXT NOT NULL, category TEXT NOT NULL,"
                " body TEXT NOT NULL DEFAULT '', sound INTEGER NOT NULL DEFAULT 0,"
                " server TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'popup',"
                " link TEXT NOT NULL DEFAULT '')")
            columns = [row["name"] for row in self.db.execute("PRAGMA table_info(pings)")]
            if "server" not in columns:  # Made by 0.2.0 beta 1.
                self.db.execute("ALTER TABLE pings ADD COLUMN server TEXT NOT NULL DEFAULT ''")
                self.db.execute("ALTER TABLE pings ADD COLUMN source TEXT NOT NULL DEFAULT 'popup'")
            if "link" not in columns:  # Made before 0.3.0.
                self.db.execute("ALTER TABLE pings ADD COLUMN link TEXT NOT NULL DEFAULT ''")
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")

    def get(self, key, default=""):
        row = self.db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else default

    def set(self, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)", (key, str(value)))

    def add(self, app, title, body="", when=None, server="", source="popup", link=""):
        """Save a ping. The message text is kept only if the user turned that on.

        The same ping can arrive twice: as a popup, and from the Discord connection with the
        server name and a link to the message. The second one completes the first.
        """
        if self.get("save_text") != "1":
            body = ""
        when = time.time() if when is None else when
        with self.db:
            # A popup that arrives late explains a sound that was already saved.
            self.db.execute("DELETE FROM pings WHERE sound = 1 AND time BETWEEN ? AND ?",
                            (when - 5, when + 2))
            twin = self.db.execute(
                "SELECT id FROM pings WHERE title = ? AND source = ? AND sound = 0"
                " AND time BETWEEN ? AND ? ORDER BY id LIMIT 1",
                (plain(title), "discord" if source == "popup" else "popup",
                 when - 10, when + 10)).fetchone()
            if twin:
                self.db.execute(
                    "UPDATE pings SET source = 'both', server = CASE ? WHEN '' THEN server ELSE ? END,"
                    " link = CASE ? WHEN '' THEN link ELSE ? END WHERE id = ?",
                    (plain(server), plain(server), link, link, twin["id"]))
                return twin["id"]
            return self.db.execute(
                "INSERT INTO pings (time, app, title, sender, channel, category, body, server,"
                " source, link) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (when, app, plain(title), *parse_title(title), plain(body), plain(server), source,
                 link),
            ).lastrowid

    def add_sound(self, app, start, end):
        """Save a sound, unless a popup or another sound explains it."""
        with self.db:
            if self.db.execute("SELECT 1 FROM pings WHERE time BETWEEN ? AND ?",
                               (start - 2, end + 2)).fetchone():
                return None
            return self.db.execute(
                "INSERT INTO pings (time, app, title, sender, channel, category, sound)"
                " VALUES (?, ?, ?, 'Unknown', '', '', 1)", (start, app, SOUND)).lastrowid

    def latest(self, sound):
        """The time of the last sound without a popup, or of the last popup."""
        return self.db.execute("SELECT COALESCE(MAX(time), 0) FROM pings WHERE sound = ?",
                               (int(sound),)).fetchone()[0]

    @staticmethod
    def _where(search, since):
        words = search.split()
        sql = "time >= ?" + " AND instr(lower(server || ' ' || title || ' ' || body), lower(?)) > 0" * len(words)
        return sql, [since, *words]

    def pings(self, search="", since=0, limit=1000, after=0):
        """Newest first."""
        where, args = self._where(search, since)
        return self.db.execute(
            f"SELECT * FROM pings WHERE {where} AND id > ? ORDER BY id DESC LIMIT ?",
            (*args, after, limit)).fetchall()

    def noisiest(self, search="", since=0):
        """Ping counts per channel. Direct messages are counted per conversation."""
        where, args = self._where(search, since)
        return self.db.execute(
            "SELECT CASE channel WHEN '' THEN title ELSE channel END AS place, category, server,"
            f" channel, sound, COUNT(*) AS count, MAX(time) AS last FROM pings WHERE {where}"
            " GROUP BY place, category, server, channel, sound ORDER BY count DESC, last DESC",
            args).fetchall()

    def last_id(self):
        return self.db.execute("SELECT COALESCE(MAX(id), 0) FROM pings").fetchone()[0]

    def version(self):
        """Changes whenever another process, such as the recorder, saves something."""
        return self.db.execute("PRAGMA data_version").fetchone()[0]

    def unseen(self):
        return self.db.execute("SELECT COUNT(*) FROM pings WHERE id > ?",
                               (int(self.get("seen", "0")),)).fetchone()[0]

    def mark_seen(self):
        self.set("seen", self.last_id())

    def clear(self):
        with self.db:
            self.db.execute("DELETE FROM pings")
        self.db.execute("VACUUM")

    def forget_text(self):
        with self.db:
            self.db.execute("UPDATE pings SET body = ''")
        self.db.execute("VACUUM")

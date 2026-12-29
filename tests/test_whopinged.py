import contextlib
import csv
import io
import json
import os
import plistlib
import sqlite3
import stat
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from whopinged import cli
from whopinged import discord
from whopinged.alerts import Alerts
from whopinged.platforms import poll_sounds
from whopinged.platforms.linux import parse
from whopinged.platforms import macos
from whopinged.store import GROUP, SOUND, Store, parse_title


def notify(app, title, body="hi", entry=None):
    hints = {"desktop-entry": {"type": "s", "data": entry}} if entry else {}
    return json.dumps({"type": "method_call", "payload": {
        "type": "susssasa{sv}i", "data": [app, 0, "", title, body, [], hints, -1]}})


class Parsing(unittest.TestCase):
    def test_titles(self):
        for title, expected in {
            "Ann (#general, Text Channels)": ("Ann", "#general", "Text Channels"),
            "Ann (#general)": ("Ann", "#general", ""),
            "Ann (she) (#a-b, Games, etc)": ("Ann (she)", "#a-b", "Games, etc"),
            "Ann": ("Ann", "", ""),
            "\u2068Ann\u2069 (\u2068#local\u2069, \u2068Text Channels\u2069)":
                ("Ann", "#local", "Text Channels"),
            "\u2068Ann (she)\u2069 (\u2068#a, b\u2069, \u2068Games (PC), etc\u2069)":
                ("Ann (she)", "#a, b", "Games (PC), etc"),
            "\u2068Ann\u2069 (\u2068#rules\u2069)": ("Ann", "#rules", ""),
            "\u2068Ann\u2069 (\u2068Ben, Cat\u2069)": ("Ann", "Ben, Cat", GROUP),
            "Ann (Movie night)": ("Ann (Movie night)", "", ""),
        }.items():
            self.assertEqual(parse_title(title), expected)

    def test_only_discord_is_recorded(self):
        self.assertEqual(parse(notify("discord", "Ann")), ("discord", "Ann", "hi"))
        self.assertEqual(parse(notify("", "Ann", entry="discord-canary"))[0], "discord-canary")
        self.assertIsNotNone(parse(notify("Vesktop", "Ann")))
        self.assertIsNone(parse(notify("Steam", "Discord sale")))

    def test_bad_input_is_ignored(self):
        for line in ("", "nope", "[]", "{}", '{"payload":{"data":[]}}', '{"payload":null}'):
            self.assertIsNone(parse(line))

    def test_control_characters_are_removed(self):
        self.assertEqual(parse(notify("discord", "A\x1b[31m\nB"))[1], "A[31m B")


class Mac(unittest.TestCase):
    def test_database(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder).resolve() / "db"
            db = sqlite3.connect(path)
            db.executescript("CREATE TABLE app (app_id INTEGER PRIMARY KEY, identifier);"
                             "CREATE TABLE record (rec_id INTEGER PRIMARY KEY, app_id, data BLOB,"
                             " delivered_date REAL); INSERT INTO app VALUES (1, 'com.hnc.Discord')")
            data = plistlib.dumps({"req": {"titl": "Ann (#general)", "body": "hi"}},
                                  fmt=plistlib.FMT_BINARY)
            self.assertEqual(macos.read(path, None), (0, []))
            db.execute("INSERT INTO record VALUES (5, 1, ?, 10.0)", (data,))
            db.commit()
            last, rows = macos.read(path, 0)
            self.assertEqual((last, len(rows)), (5, 1))
            self.assertEqual(macos.parse(*rows[0][:2]), ("com.hnc.Discord", "Ann (#general)", "hi"))
            self.assertIsNone(macos.parse("com.apple.mail", data))
            self.assertIsNone(macos.parse("com.hnc.Discord", b"junk"))
            db.close()
            with self.assertRaises(macos.NoAccess):
                macos.read(path.with_name("missing"), None)


class Sounds(unittest.TestCase):
    def test_polling(self):
        states = iter([set(), {"Discord"}, {"Discord"}, set()])
        app, start, end = next(poll_sounds(lambda: next(states), interval=0.01))
        self.assertEqual(app, "Discord")
        self.assertGreater(end, start)


class FakeDiscord:
    """Answers like Discord does, including a notification that interrupts an answer."""

    def __init__(self):
        self.replies = b""

    def write(self, data):
        kind, size = struct.unpack("<II", data[:8])
        message = json.loads(data[8:])
        if kind == 0:
            return self.reply({"evt": "READY"})
        ping = {"evt": "NOTIFICATION_CREATE", "data": {
            "channel_id": "5", "title": "Ann (#a)", "body": "hi", "message": {"id": "7"}}}
        answers = {"GET_CHANNEL": {"guild_id": "9"}, "GET_GUILD": {"name": "Club"}}
        if message["cmd"] == "SUBSCRIBE":
            self.reply(ping)
        self.reply({"nonce": message["nonce"], "data": answers.get(message["cmd"], {})})

    def reply(self, message):
        data = json.dumps(message).encode()
        self.replies += struct.pack("<II", 1, len(data)) + data

    def read(self, size):
        size = min(size, 7)  # Data can arrive in pieces.
        data, self.replies = self.replies[:size], self.replies[size:]
        return data

    def close(self):
        pass


class DiscordConnection(unittest.TestCase):
    def test_notifications(self):
        class Connection(discord.Connection):
            def __init__(self, client_id):
                self.waiting, self.pipe = [], FakeDiscord()
                self.send(0, {})
                self.receive()

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.dict(os.environ, WHOPINGED_DATA=folder), \
                mock.patch.object(discord, "Connection", Connection):
            self.assertEqual(list(discord.notifications()), [])
            discord.keep("1", {"access_token": "a", "refresh_token": "b", "expires_in": 604800})
            if os.name != "nt":
                self.assertEqual(stat.S_IMODE(discord.token_file().stat().st_mode), 0o600)
            events = discord.notifications()
            self.assertIsNone(next(events))
            self.assertEqual(next(events), 
                             ("Ann (#a)", "hi", "Club", "discord://discord.com/channels/9/5/7"))
            with self.assertRaises(discord.DiscordError):
                next(events)


class MacReader(unittest.TestCase):
    def test_nothing_is_skipped_after_a_failed_read(self):
        from whopinged.platforms import NoAccess, macos
        data = plistlib.dumps({"req": {"titl": "Ann (#a)", "body": "hi"}})
        reads = [(7, []), NoAccess("locked"), (8, [("com.hnc.Discord", data, 1.0)])]
        with mock.patch.object(macos, "read", side_effect=reads) as read, \
                mock.patch.object(macos, "database"), mock.patch.object(macos, "last", None), \
                mock.patch.object(macos.time, "sleep"):
            first = macos.popups()
            self.assertIsNone(next(first))
            with self.assertRaises(NoAccess):
                next(first)
            second = macos.popups()
            self.assertIsNone(next(second))
            self.assertEqual(next(second)[1], "Ann (#a)")
            self.assertEqual(read.call_args.args[1], 7)


class Storage(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.dir.name) / "pings.db")

    def tearDown(self):
        self.store.db.close()
        self.dir.cleanup()

    def test_private_by_default(self):
        self.store.add("discord", "Ann", "secret")
        self.assertEqual(self.store.pings()[0]["body"], "")
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(self.store.path.stat().st_mode), 0o600)
        self.store.set("save_text", "1")
        self.store.add("discord", "Ann", "kept")
        self.assertEqual(self.store.pings()[0]["body"], "kept")
        self.store.forget_text()
        self.assertEqual(self.store.pings()[0]["body"], "")

    def test_invisible_marks_are_not_stored(self):
        self.store.add("discord", "\u2068Ann\u2069 (\u2068#x\u2069)")
        ping = self.store.pings()[0]
        self.assertEqual((ping["title"], ping["channel"]), ("Ann (#x)", "#x"))

    def test_search_range_and_counts(self):
        for i in range(3):
            self.store.add("discord", f"User{i} (#raid, Games)", when=100 + i)
        self.store.add("discord", "Ann", when=200)
        self.assertEqual(len(self.store.pings("RAID user1")), 1)
        self.assertEqual(len(self.store.pings("100%")), 0)
        self.assertEqual(len(self.store.pings(since=150)), 1)
        top = self.store.noisiest()
        self.assertEqual([(r["place"], r["count"]) for r in top], [("#raid", 3), ("Ann", 1)])

    def test_sound_only(self):
        self.store.add("discord", "Ann", when=100)
        self.assertIsNone(self.store.add_sound("Discord", 101, 102))
        self.assertIsNone(self.store.add_sound("Discord", 97, 98.5))
        self.assertIsNotNone(self.store.add_sound("Discord", 200, 201))
        ping = self.store.pings()[0]
        self.assertEqual((cli.where(ping), ping["sender"]), (SOUND, "Unknown"))
        self.assertEqual((self.store.latest(sound=True), self.store.latest(sound=False)), (200, 100))

    def test_late_popup_replaces_sound(self):
        self.store.add_sound("Discord", 100, 101)
        self.store.add("discord", "Ann", when=103)
        self.assertEqual([p["title"] for p in self.store.pings()], ["Ann"])

    def test_one_alert_per_conversation(self):
        for title, when in (("Ann (#a)", 1000), ("Ben (#a)", 1010), ("Ann (#b)", 1020),
                            ("Ann", 1030), ("Ann (#a)", 1500), ("Ann (#a)", 2200)):
            self.store.add("discord", title, when=when)
        self.store.add_sound("Discord", 5000, 5001)
        alerts = Alerts()
        pings = list(reversed(self.store.pings()))
        starts = [p["time"] for p in alerts.new_conversations(pings)]
        self.assertEqual(starts, [1000, 1020, 1030, 2200])
        self.assertEqual(alerts.new_conversations(pings[5:6]), [])

    def test_server_name_completes_the_popup(self):
        for i in range(3):  # Three quick messages with the same title stay three pings.
            self.store.add("discord", "Ann (#a, Games)", when=100 + i)
            self.store.add("discord", "Ann (#a, Games)", when=100.2 + i, server="Club",
                           source="discord")
        self.store.add("discord", "Ann (#a, Games)", when=200, server="Club", source="discord")
        self.store.add("discord", "Ann (#a, Games)", when=200.1)
        self.assertEqual([p["server"] for p in self.store.pings()], ["Club"] * 4)
        self.assertEqual(cli.where(self.store.pings()[0]), "Club > #a")
        self.assertEqual(len(self.store.pings("club #a")), 4)

    def test_links(self):
        data = {"channel_id": "5", "message": {"id": "7"}}
        link = discord.message_link(data, None)
        self.assertEqual(link, "discord://discord.com/channels/@me/5/7")
        self.assertEqual(discord.message_link({"channel_id": "5"}, "9"), "")
        try:
            from PySide6.QtCore import QUrl
        except ImportError:
            pass  # Only the window needs Qt.
        else:
            self.assertEqual(QUrl(link, QUrl.StrictMode).toString(), link)
        self.assertEqual(discord.message_link({**data, "channel_id": "5/../x"}, "9"), "")
        self.store.add("discord", "Ann", when=100, source="discord", link=link)
        self.store.add("discord", "Ann", when=100.5)
        self.assertEqual([p["link"] for p in self.store.pings()], [link])

    def test_older_history_is_kept(self):
        path = Path(self.dir.name) / "old.db"
        db = sqlite3.connect(path)
        db.execute("CREATE TABLE pings (id INTEGER PRIMARY KEY AUTOINCREMENT, time REAL, app TEXT,"
                   " title TEXT, sender TEXT, channel TEXT, category TEXT, body TEXT DEFAULT '',"
                   " sound INTEGER DEFAULT 0)")
        db.execute("INSERT INTO pings (time, app, title, sender, channel, category)"
                   " VALUES (1, 'discord', 'Ann', 'Ann', '', '')")
        db.commit()
        db.close()
        store = Store(path)
        store.add("discord", "Ben", server="Club", source="discord")
        self.assertEqual([p["server"] for p in store.pings()], ["Club", ""])
        store.db.close()

    def test_unseen(self):
        self.store.add("discord", "Ann")
        self.assertEqual(self.store.unseen(), 1)
        self.store.mark_seen()
        self.assertEqual(self.store.unseen(), 0)
        self.store.clear()
        self.store.add("discord", "Bob")
        self.assertEqual(self.store.unseen(), 1)

    def test_csv_export_is_safe(self):
        self.store.add("discord", "=1+1 (#x)")
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.export(self.store, "csv")
        row = next(csv.DictReader(io.StringIO(out.getvalue())))
        self.assertEqual(row["sender"], "'=1+1")


if __name__ == "__main__":
    unittest.main()

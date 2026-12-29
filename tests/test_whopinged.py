import contextlib
import csv
import io
import json
import os
import plistlib
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path

from whopinged import cli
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
        new = self.store.noisiest(after=pings[3]["id"])
        self.assertEqual([(r["place"], r["count"]) for r in new if not r["sound"]], [("#a", 2)])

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

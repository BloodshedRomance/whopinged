"""Command line entry point."""
import argparse
import csv
import json
import sys
import time

from . import __version__
from .store import DM, SOUND, Store


def where(ping):
    if ping["sound"]:
        return SOUND
    if not ping["channel"]:
        return DM
    return ping["channel"] + (f" ({ping['category']})" if ping["category"] else "")


def show(ping):
    stamp = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ping["time"]))
    text = f"{stamp}  {where(ping)}  {ping['sender']}"
    print(text + (f": {ping['body']}" if ping["body"] else ""), flush=True)


def follow(store):
    last = store.last_id()
    try:
        while True:
            for ping in reversed(store.pings(after=last)):
                show(ping)
                last = ping["id"]
            time.sleep(0.5)
    except KeyboardInterrupt:
        return 0


def export(store, kind):
    columns = ["time", "app", "title", "sender", "channel", "category", "body", "sound"]
    rows = [{c: p[c] for c in columns} for p in reversed(store.pings(limit=-1))]
    for row in rows:
        row["time"] = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(row["time"]))
    if kind == "json":
        json.dump(rows, sys.stdout, indent=2, ensure_ascii=False)
        print()
        return 0
    out = csv.DictWriter(sys.stdout, columns)
    out.writeheader()
    for row in rows:
        # Other people choose these names. Stop spreadsheets reading them as formulas.
        out.writerow({k: "'" + v if str(v)[:1] in tuple("=+-@") else v for k, v in row.items()})
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="whopinged", description="See where Discord notifications came from.")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command")
    gui = sub.add_parser("gui", help="open the window (default)")
    gui.add_argument("--tray", action="store_true", help="start hidden in the system tray")
    recent = sub.add_parser("list", help="print recent pings")
    recent.add_argument("search", nargs="*", help="only pings containing these words")
    recent.add_argument("-n", type=int, default=20, help="how many (default 20)")
    recent.add_argument("-f", "--follow", action="store_true", help="keep printing new pings")
    sub.add_parser("top", help="print the noisiest channels")
    out = sub.add_parser("export", help="write the whole history to standard output")
    out.add_argument("format", choices=["csv", "json"])
    sub.add_parser("record", help="run the recorder in this terminal")
    sub.add_parser("setup", help="start at login; on Linux also add menu entries")
    sub.add_parser("remove", help="undo setup; the history is kept")
    args = parser.parse_args(argv)
    if sys.platform == "win32" and sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8", newline="" if args.command == "export" else None)

    if args.command in (None, "gui"):
        try:
            from .gui import run
        except ImportError as error:
            print(f"The window needs PySide6 ({error}).", file=sys.stderr)
            return 1
        return run(tray=getattr(args, "tray", False))
    if args.command == "record":
        from .recorder import record
        return record()
    if args.command in ("setup", "remove"):
        from . import setup
        return setup.install() if args.command == "setup" else setup.remove()

    store = Store()
    if args.command == "list":
        pings = store.pings(" ".join(args.search), limit=args.n)
        for ping in reversed(pings):
            show(ping)
        if args.follow:
            return follow(store)
        if not pings:
            print("No pings found.")
    elif args.command == "top":
        for row in store.noisiest():
            extra = row["category"] if row["channel"] or row["sound"] else DM
            print(f"{row['count']:6}  {row['place']}" + (f" ({extra})" if extra else ""))
    else:
        return export(store, args.format)
    return 0

"""The optional connection to the Discord app, which adds server names.

Discord's local RPC interface reports each notification with its channel. An app that Discord
hasn't approved only works for its owner and invited testers, so people use their own.
See docs/connect-discord.md.
"""
import base64
import hashlib
import json
import os
import secrets
import socket
import ssl
import struct
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

from .store import data_dir

API = "https://discord.com/api/oauth2/token"
REDIRECT = "http://localhost"
SCOPES = ["rpc", "rpc.notifications.read"]
DAY = 86400


class DiscordError(Exception):
    """Something the user should be told about."""


class Refused(DiscordError):
    """The saved access no longer works."""


# Saved access

def token_file():
    return data_dir() / "discord.json"


def load():
    try:
        return json.loads(token_file().read_text())
    except (OSError, ValueError):
        return None


def save(token):
    temporary = token_file().with_suffix(".tmp")
    temporary.unlink(missing_ok=True)
    with open(os.open(temporary, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600), "w") as out:
        json.dump(token, out)
    temporary.replace(token_file())


def post(url, **fields):
    context = ssl.create_default_context()
    if sys.platform == "darwin":  # Python on a Mac doesn't use the system's certificates.
        import certifi
        context.load_verify_locations(certifi.where())
    request = urllib.request.Request(
        url, urllib.parse.urlencode(fields).encode(), {"User-Agent": "WhoPinged"})
    try:
        with urllib.request.urlopen(request, timeout=20, context=context) as reply:
            return json.loads(reply.read() or b"{}")
    except urllib.error.HTTPError as error:
        text = error.read(500).decode(errors="replace")
        kind = Refused if error.code in (400, 401) else DiscordError
        raise kind(f"Discord answered {error.code}: {text}") from error
    except OSError as error:
        raise DiscordError(f"Could not reach discord.com: {error}") from error


def keep(client_id, reply):
    save({"client_id": client_id, "access_token": reply["access_token"],
          "refresh_token": reply["refresh_token"],
          "expires": time.time() + reply["expires_in"]})


def fresh_token():
    """Return the saved access, renewed if it is about to run out."""
    token = load()
    if token and token["expires"] < time.time() + DAY:
        keep(token["client_id"], post(API, client_id=token["client_id"],
                                      grant_type="refresh_token",
                                      refresh_token=token["refresh_token"]))
        token = load()
    return token


# The local connection

def addresses():
    if sys.platform == "win32":
        return [rf"\\.\pipe\discord-ipc-{n}" for n in range(10)]
    folders = [os.environ[name] for name in ("XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP")
               if os.environ.get(name)] + ["/tmp"]
    inside = ("", "app/com.discordapp.Discord", "snap.discord")  # Flatpak and Snap
    return [str(Path(folder, sub, f"discord-ipc-{n}"))
            for folder in folders for sub in inside for n in range(10)]


class Connection:
    def __init__(self, client_id):
        self.waiting = []
        for address in addresses():
            try:
                if sys.platform == "win32":
                    self.pipe = open(address, "r+b", buffering=0)
                else:
                    link = socket.socket(socket.AF_UNIX)
                    link.connect(address)
                    self.pipe = link.makefile("rwb", buffering=0)
                    link.close()  # The file keeps the connection open.
                break
            except OSError:
                continue
        else:
            raise DiscordError("Discord isn't running on this computer.")
        self.send(0, {"v": 1, "client_id": client_id})
        self.receive()

    def close(self):
        self.pipe.close()

    def send(self, kind, message):
        data = json.dumps(message).encode()
        self.pipe.write(struct.pack("<II", kind, len(data)) + data)

    def read(self, size):
        data = b""
        while len(data) < size:
            part = self.pipe.read(size - len(data))
            if not part:
                raise DiscordError("Discord closed the connection.")
            data += part
        return data

    def receive(self):
        try:
            kind, size = struct.unpack("<II", self.read(8))
            message = json.loads(self.read(size))
        except (OSError, ValueError) as error:
            raise DiscordError(f"Lost the connection to Discord: {error}") from error
        if kind == 2:
            raise DiscordError(f"Discord closed the connection: {message.get('message', '')}")
        return message

    def ask(self, command, event=None, **args):
        nonce = str(uuid.uuid4())
        message = {"cmd": command, "nonce": nonce, "args": args}
        if event:
            message["evt"] = event
        try:
            self.send(1, message)
        except OSError as error:
            raise DiscordError(f"Lost the connection to Discord: {error}") from error
        while True:
            reply = self.receive()
            if reply.get("nonce") == nonce:
                break
            self.waiting.append(reply)
        if reply.get("evt") == "ERROR":
            raise Refused(reply["data"].get("message", "Discord refused."))
        return reply["data"]

    def next_event(self):
        return self.waiting.pop(0) if self.waiting else self.receive()


def connect(client_id):
    """Ask the user, in Discord, for access. Waits until they answer."""
    if not client_id.isdigit():
        raise DiscordError("The client ID should be a long number.")
    connection = Connection(client_id)
    try:
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        reply = connection.ask("AUTHORIZE", client_id=client_id, scopes=SCOPES,
                               code_challenge=challenge.rstrip(b"=").decode(),
                               code_challenge_method="S256")
        keep(client_id, post(API, client_id=client_id, grant_type="authorization_code",
                             code=reply["code"], redirect_uri=REDIRECT, code_verifier=verifier))
    finally:
        connection.close()


def disconnect():
    token = load()
    token_file().unlink(missing_ok=True)
    if token:
        post(API + "/revoke", client_id=token["client_id"], token=token["refresh_token"],
             token_type_hint="refresh_token")


def message_link(data, guild):
    """The address that opens a notification's message in the Discord app."""
    ids = str(data.get("channel_id")), str((data.get("message") or {}).get("id"))
    if not all(i.isascii() and i.isdigit() for i in ids) or guild and not str(guild).isdigit():
        return ""
    return f"discord://-/channels/{guild or '@me'}/{'/'.join(ids)}"


def open_message(link):
    """Show a message in the Discord app. Qt can't do this, because it rejects the host "-"."""
    if not link.startswith("discord://-/channels/"):
        raise ValueError(link)
    if sys.platform == "win32":
        os.startfile(link)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", link],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def notifications():
    """Yield (title, body, server, link) for each notification while connected."""
    token = fresh_token()
    if not token:
        return
    connection = Connection(token["client_id"])
    try:
        connection.ask("AUTHENTICATE", access_token=token["access_token"])
        connection.ask("SUBSCRIBE", event="NOTIFICATION_CREATE")
        yield None  # Connected.
        servers = {}
        while True:
            event = connection.next_event()
            if load() is None:
                return  # The user disconnected.
            if event.get("evt") != "NOTIFICATION_CREATE":
                continue
            data = event["data"]
            channel = data.get("channel_id")
            guild, name = servers.get(channel, ((data.get("message") or {}).get("guild_id"), ""))
            if channel not in servers:
                try:
                    guild = connection.ask("GET_CHANNEL", channel_id=channel).get("guild_id")
                    if guild:
                        name = connection.ask("GET_GUILD", guild_id=guild, timeout=5).get("name", "")
                    servers[channel] = guild, name
                except Refused:
                    pass  # Try again with the next message.
            yield (data.get("title") or "", data.get("body") or "", name,
                   message_link(data, guild))
    finally:
        connection.close()

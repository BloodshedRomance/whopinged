"""Send a real notification and a real sound, and check that the recorder saves them.

Run it on a desktop session. It uses a temporary history, but a WhoPinged
that is already running will also save the test ping.
"""
import os
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

TITLE = "WhoPinged test (#not-a-real-channel, Test)"
# Discord wraps each name in invisible direction marks.
SENT = "\u2068WhoPinged test\u2069 (\u2068#not-a-real-channel\u2069, \u2068Test\u2069)"
TOAST = """
[Windows.UI.Notifications.ToastNotificationManager,Windows.UI.Notifications,ContentType=WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument,Windows.Data.Xml.Dom,ContentType=WindowsRuntime] > $null
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml('<toast><visual><binding template="ToastGeneric"><text>%s</text><text>hi</text></binding></visual></toast>')
$id = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($id).Show((New-Object Windows.UI.Notifications.ToastNotification $x))
""" % SENT
SENDERS = {
    "linux": ["notify-send", "-a", "discord", SENT, "hi"],
    "darwin": ["osascript", "-e", f'display notification "hi" with title "{SENT}"'],
    "win32": ["powershell", "-NoProfile", "-Command", TOAST],
}


def play(path):
    if sys.platform == "win32":
        code = f"import winsound; winsound.PlaySound(r'{path}', winsound.SND_FILENAME)"
        return [sys.executable, "-c", code]
    if sys.platform == "darwin":
        return ["afplay", str(path)]
    return ["paplay", "--client-name=discord", str(path)]


def main():
    folder = tempfile.mkdtemp()
    # These programs stand in for Discord.
    os.environ.update(WHOPINGED_DATA=folder, WHOPINGED_CLIENTS="script,powershell,afplay,python")
    from whopinged.store import SOUND, Store
    tone = Path(folder) / "tone.wav"
    with wave.open(str(tone), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(44100)
        out.writeframes(bytes(2 * 44100 * 2))
    recorder = subprocess.Popen([sys.executable, "-m", "whopinged", "record"])
    try:
        time.sleep(6)
        player = subprocess.Popen(play(tone))
        if sys.platform == "darwin":
            from whopinged.platforms.macos import CoreAudio
            audio = CoreAudio()
            for _ in range(4):
                time.sleep(0.4)
                print("audio:", [(audio.name(i), audio.is_playing(i))
                                 for i in audio.processes() or []], flush=True)
        played = player.wait() == 0
        time.sleep(6)
        print("popup:", subprocess.run(SENDERS[sys.platform]).returncode, flush=True)
        sent = time.time()
        store = Store()
        while time.time() < sent + 45 and not store.get("access"):
            if any(p["title"] == TITLE for p in store.pings()):
                print(f"popup saved after {time.time() - sent:.1f} s", flush=True)
                break
            time.sleep(0.5)
        else:
            if sys.platform == "darwin" and not store.get("access"):
                from whopinged.platforms import macos
                rows = macos.read(macos.database(), 0)[1]
                print("database:", [(app, len(data)) for app, data, _ in rows][-10:], flush=True)
        time.sleep(3)  # Time for a wrong second copy to show up.
        assert recorder.poll() is None, "the recorder stopped"
        titles = [p["title"] for p in store.pings()]
        print("access:", store.get("access") or "ok", "saved:", titles)
        assert all(p["channel"] == "#not-a-real-channel" for p in store.pings() if p["title"] == TITLE)
        # The recorder can't be judged where the computer has no speaker or refuses access.
        failed = False
        for name, title, possible in (("POPUP", TITLE, not store.get("access")),
                                      ("SOUND", SOUND, played)):
            passed = titles.count(title) == 1
            print(name, "PASS" if passed else "FAIL" if possible else "SKIPPED, not possible here")
            failed |= possible and not passed
        return int(failed)
    finally:
        recorder.kill()


if __name__ == "__main__":
    sys.exit(main())

![WhoPinged? Find the Discord ping that won't shut up.](docs/social-preview.png)

# WhoPinged: better Discord notifications

**Are you absolutely fed the f\*\*k up with Discord notifications not telling you where the actual f\*\*k they came from?**

Well, I f\*\*\*ing was. *Ding.* Who was that? No idea. *Ding ding ding.* Which server? Go f\*\*k yourself, that's which server. So I got to click through every single one of them, one by one, looking for whichever channel wouldn't shut the f\*\*k up. I had almost everything muted. **It still wouldn't stop.**

I shouldn't have had to build this. Nobody should have to install a whole separate app to find out who messaged them. But here we f\*\*\*ing are.

## Double-click the ping. Go to the damn message. That's it. That's all I wanted.

WhoPinged tells you the **server**, the **channel** and **who the f\*\*k it was**. Double-click it, and Discord goes straight to that exact message. Not the server. Not "somewhere in here, good luck". **The message.**

It's a free, open source Discord notification tracker for Windows, macOS and Linux. It keeps a searchable history of your Discord notifications, so you can see who pinged you, in which server and channel, and which channels ping you the most.

> WhoPinged is an independent project. It is not affiliated with, endorsed by or sponsored by Discord. Discord is a trademark of Discord Inc.

![Discord notification history in WhoPinged, showing the server, channel and sender of each ping](docs/history.png)

## What it does

- **Opens the exact message** in Discord when you double-click a ping, click an alert or pick a ping from the tray menu
- **Names the server and channel** for every ping
- Records every Discord ping with its time, sender and channel
- Logs short sounds Discord played **without** a popup
- Lists every new ping with its time, and ranks the noisiest channels
- Can alert you once per conversation instead of once per message
- Shows the number of new pings, and the latest ones, in the system tray or menu bar
- Searches, prints, follows and exports your history from the terminal

The first two need a one-time, 2-minute [connection to Discord](docs/connect-discord.md).

It doesn't use your account token or modify the Discord client. It reads the notifications Discord sends to your computer and, if you connect it, asks the Discord app which server each one came from. Your history stays on your computer, and message text isn't saved unless you turn that on.

## Install

### Windows

1. Download `WhoPinged-Windows.zip` from [Releases](https://github.com/BloodshedRomance/whopinged/releases) and extract it somewhere permanent.
2. Run `WhoPinged.exe`. The app isn't signed, so Windows may warn you. Choose **More info > Run anyway**.
3. If WhoPinged says it can't see where pings come from, connect it to Discord with the [2-minute guide](docs/connect-discord.md), or press **Open settings** and allow notification access.
4. Tick **Start when I log in**.

### macOS

1. Download the Apple silicon or Intel zip from [Releases](https://github.com/BloodshedRomance/whopinged/releases), open it, and move WhoPinged to your Applications folder.
2. Open it. The app isn't signed by a registered developer, so macOS will block it the first time. Go to **System Settings > Privacy & Security**, find WhoPinged and choose **Open Anyway**.
3. Click **Connect to Discord…** and follow the [2-minute guide](docs/connect-discord.md).
4. Tick **Start when I log in**.

The Apple silicon version needs macOS 26 or newer. On an older version, use the Intel one.

**Without the Discord connection,** press **Open settings**, turn on WhoPinged under **Full Disk Access**, then quit and reopen it. You won't see server names. Full Disk Access is a big permission. macOS has no smaller one that lets an app read notifications from other apps. WhoPinged uses it only to read the notification database, and you can check that in [`macos.py`](whopinged/platforms/macos.py). After an update, you may need to remove WhoPinged from the list with **−** and add it again.

### Linux

**Arch, CachyOS and similar:** install [`whopinged`](https://aur.archlinux.org/packages/whopinged) from the AUR:

```sh
paru -S whopinged
```

Or download the `.pkg.tar.zst` file from [Releases](https://github.com/BloodshedRomance/whopinged/releases) and install it with pacman:

```sh
sudo pacman -U whopinged-*.pkg.tar.zst
```

Then open WhoPinged and press **Start recording**, or run `whopinged setup`. For server names, click **Connect to Discord…** and follow the [2-minute guide](docs/connect-discord.md).

**Other distributions:** you need systemd and Python 3.10 or newer. Sound tracking also needs `pactl`, which works with PipeWire and PulseAudio. Install with [pipx](https://pipx.pypa.io), which keeps Python apps separate from your system:

```sh
pipx install "whopinged[gui] @ git+https://github.com/BloodshedRomance/whopinged"
whopinged setup
```

`whopinged setup` starts the recorder, adds WhoPinged to your application menu, and opens it in the tray when you log in.

## How it works

Here's the part that really pisses me off: **Discord knew the whole f\*\*\*ing time.** It knows the exact server, channel and message behind every single ping. It just doesn't bother putting the server in the popup. So WhoPinged asks it:

1. The Discord app on your computer lets other programs connect to it, if you allow them. You do that once, by clicking **Authorize**.
2. For each ping, Discord tells WhoPinged who sent it, and the ID numbers of its channel and message.
3. WhoPinged asks the Discord app which server that channel is in, and what the server is called.
4. It saves a link to the message. When you double-click the ping, your computer opens that link in Discord.

As a backup, WhoPinged also reads your system's own notifications where it's allowed to, and notices when Discord plays a sound. A sound with no details is listed as **Sound only**.

WhoPinged talks to the Discord app on your own computer. It only goes online to get, renew and cancel its access key with Discord.

## Discord notification sound but no notification?

For a sound on its own, WhoPinged can only tell you that Discord made it and when. It lists those as **Sound only**. Try [connecting to Discord](docs/connect-discord.md) first, because WhoPinged then doesn't depend on reading popups. To get the popups back, check:

1. **Discord > Settings > Appearance > Streamer Mode:** turn off **Disable notifications**. Streamer Mode can turn itself on when OBS is open. Popups can then appear on your stream if you capture that screen.
2. **Discord > Settings > Notifications:** desktop notifications are on.
3. **Your system's notification settings:** Discord is allowed to send notifications.

## Server names and messages

Popups name the channel but not the server. To see both, such as `My Server > #general`, click **Connect to Discord…** and follow the [2-minute guide](docs/connect-discord.md). You need a free Discord application of your own, because Discord doesn't let unapproved apps do this for everyone. You make it once, then use the same client ID on [all your computers](docs/connect-discord.md#add-another-computer).

Once connected, double-click a ping, or select it and click **Open message**, and Discord jumps to that message. Clicking an alert or a ping in the tray menu does the same. To read messages without opening Discord, tick **Save message text**.

## Too many Discord notifications?

Discord makes a sound for every message. WhoPinged can tell you once when a channel or person starts messaging, then count quietly until 10 minutes pass without a ping:

1. In WhoPinged, tick **One alert per conversation**.
2. In **Discord > Settings > Notifications**, turn off the message sound. Leave desktop notifications on, because WhoPinged reads those.

The **New** tab lists every ping since you last looked. Click a column heading to sort by it. The **Noisiest** tab shows who to mute first:

![The noisiest Discord channels, ranked by number of notifications](docs/noisiest.png)

## Common questions

**How do I see where a Discord notification came from?**
Install WhoPinged and [connect it to Discord](docs/connect-discord.md). Every new ping is listed with its server, channel and sender.

**Who pinged me on Discord, and where's the message?**
Double-click the ping in WhoPinged. Discord opens at that message.

**Can I see my Discord notification history?**
Yes, from when you install WhoPinged. It can't recover older notifications.

**Which Discord server keeps pinging me?**
Open the **Noisiest** tab. It ranks channels by how often they ping you, so you know what to mute.

**Is this a Discord bot or a client mod?**
Neither. It's a separate desktop app. Nothing joins your servers, and your Discord client isn't modified.

## Terminal commands

| Command | What it does |
|---|---|
| `whopinged` | Open the window |
| `whopinged list` | Print the last 20 pings |
| `whopinged list -n 50 raid` | Print the last 50 that contain "raid" |
| `whopinged list -f` | Keep printing new pings |
| `whopinged top` | Print the noisiest channels |
| `whopinged export csv` | Export everything (`csv` or `json`) |
| `whopinged connect CLIENT_ID` | [Connect to Discord](docs/connect-discord.md) for server names |
| `whopinged disconnect` | Disconnect from Discord |
| `whopinged doctor` | Check what works, for bug reports |
| `whopinged remove` | Stop starting at login; on Linux also stop recording and remove the menu entries |

In the Windows download, use `whopinged-cli.exe`. On a Mac, use `/Applications/WhoPinged.app/Contents/MacOS/WhoPinged`.

## Limits

- Without the Discord connection, there's no server name. WhoPinged shows the channel's category instead, which often gives it away.
- Server names and opening messages only work for pings that arrive while WhoPinged is connected to Discord.
- It can't recover pings from before you installed it.
- On Windows and macOS it records while WhoPinged is open, including when it's hidden in the tray or menu bar. On Linux a background service records all the time.
- Any short Discord sound can be logged as "Sound only", including someone joining your voice channel. On Windows and macOS, pings during a voice call can't be told apart from the call.
- Sound tracking on a Mac needs macOS 14.4 or newer.
- Discord normally doesn't send a notification for the channel you're looking at, so WhoPinged won't list it.
- It works with the desktop app, not Discord in a web browser.

It records real Discord pings, with server names, on Linux and macOS. On Windows, that hasn't been confirmed yet, so [reports](https://github.com/BloodshedRomance/whopinged/issues) are welcome.

## Your data

The history is one SQLite file. To delete it, use **Clear history** in the window or remove the file. If you connect to Discord, the access key is in `discord.json` in the same folder. **Disconnect Discord** deletes it.

| System | Location |
|---|---|
| Windows | `%LOCALAPPDATA%\WhoPinged\pings.db` |
| macOS | `~/Library/Application Support/WhoPinged/pings.db` |
| Linux | `~/.local/share/whopinged/pings.db` |

## Development

```sh
python -m unittest discover -s tests
python tests/live.py
python -m whopinged
```

`tests/live.py` sends a real notification and plays a silent sound. To build the Windows or Mac app, install `pyinstaller` and `pillow`, then run `pyinstaller packaging/whopinged.spec`.

Bug reports and pull requests are welcome.

## License

[GPL-3.0-or-later](LICENSE)

# WhoPinged

Discord made a noise. Which channel was it?

WhoPinged keeps a searchable history of your Discord notifications on Linux, so you can see who pinged you, in which channel, and which channels ping you the most.

![Ping history with new pings in bold](docs/history.png)

## What it does

- Records every Discord popup with its time, sender, channel and category, even while the window is closed
- Logs short sounds Discord played **without** a popup
- Ranks the noisiest channels and conversations
- Shows the number of new pings, and the latest ones, in the system tray
- Searches, prints, follows and exports your history from the terminal

It doesn't log in to Discord, use your token or modify the client. It reads the notifications Discord sends to your desktop. Everything stays on your computer, and message text isn't saved unless you turn that on.

## Install

You need Linux with systemd, Python 3.10 or newer, and PySide6 for the window. Sound tracking also needs `pactl`, which works with PipeWire and PulseAudio.

On Arch, CachyOS and similar:

```sh
sudo pacman -S --needed python-pipx pyside6 libpulse
pipx install --system-site-packages git+https://github.com/BloodshedRomance/whopinged
whopinged setup
```

On other distributions, let pipx install PySide6:

```sh
pipx install "whopinged[gui] @ git+https://github.com/BloodshedRomance/whopinged"
whopinged setup
```

`whopinged setup` starts the recorder, adds WhoPinged to your application menu, and opens it in the tray when you log in.

## Hearing pings but seeing no popup?

Only the popup says where a ping came from. For a sound on its own, WhoPinged can tell you that Discord made it and when, but not which channel it was.

The usual cause is Discord's Streamer Mode, which can turn itself on when OBS is open. In Discord, open **Settings > Streamer Mode** and turn off **Disable Notifications**. Popups can then appear on your stream if you capture that screen.

Also check that **Settings > Notifications > Enable Desktop Notifications** is on.

## Terminal commands

| Command | What it does |
|---|---|
| `whopinged` | Open the window |
| `whopinged list` | Print the last 20 pings |
| `whopinged list -n 50 raid` | Print the last 50 that contain "raid" |
| `whopinged list -f` | Keep printing new pings |
| `whopinged top` | Print the noisiest channels |
| `whopinged export csv` | Export everything (`csv` or `json`) |
| `whopinged remove` | Stop recording and remove the menu entries |

## Limits

- Discord doesn't put the server name in its popups, so WhoPinged can't show it. The category usually gives it away.
- It can't recover pings from before you installed it.
- Any short Discord sound can be logged as "Sound only", including someone joining your voice channel or a short clip.
- Discord doesn't show a popup for the channel you're looking at.
- It works with the desktop app and with clients such as Vesktop and Legcord, but not with Discord in a web browser. This is an early version, developed on KDE Plasma and tested with simulated notifications and sounds. Reports from real use are welcome.

## Your data

The history is one SQLite file, `~/.local/share/whopinged/pings.db`, readable only by your user. To delete it, use **Clear history** in the window or remove the file.

## Development

```sh
python -m unittest discover -s tests
python -m whopinged
```

Bug reports and pull requests are welcome.

## License

[GPL-3.0-or-later](LICENSE). WhoPinged is not affiliated with or endorsed by Discord.

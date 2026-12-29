See which server and channel that Discord ping came from.

**New in 0.3.0**
- **Open the message itself.** Double-click a ping and Discord jumps to that exact message. The **Open message** button, the tray menu and alerts do the same. You need to [connect WhoPinged to Discord](https://github.com/BloodshedRomance/whopinged/blob/main/docs/connect-discord.md), and it works for pings that arrive after you update
- **Drag columns to any width.** WhoPinged remembers them
- Point at a long message to read all of it, if you save message text

| Your computer | Download |
|---|---|
| Windows | `WhoPinged-Windows.zip` |
| Mac with an M-series chip | `WhoPinged-Mac-Apple-silicon.zip` on macOS 26 or newer. On older versions, use `WhoPinged-Mac-Intel.zip`, which runs through Rosetta. |
| Mac with an Intel chip | `WhoPinged-Mac-Intel.zip` |
| Arch or CachyOS | `whopinged-*.pkg.tar.zst`, installed with `sudo pacman -U`, or `whopinged` from the AUR |
| Other Linux | `whopinged-*.whl`, installed with pipx |

**Read the [install steps](https://github.com/BloodshedRomance/whopinged#install) first.** The Windows and Mac apps aren't signed, so your system will warn you the first time.

**What has been tested**
- **Linux:** real Discord pings, including server names
- **macOS:** real Discord pings, including server names
- **Windows:** the app starts and runs, but reading notifications hasn't been confirmed yet

If you hear pings but see no popups, open Discord > Settings > Appearance > Streamer Mode and turn off **Disable notifications**.

---

WhoPinged is an independent project. It is not affiliated with, endorsed by or sponsored by Discord. Discord is a trademark of Discord Inc.

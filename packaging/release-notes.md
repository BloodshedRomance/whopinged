See which server and channel that Discord ping came from.

**New in this version**
- **Server names:** [connect WhoPinged to Discord](https://github.com/BloodshedRomance/whopinged/blob/main/docs/connect-discord.md) to see `My Server > #general`
- **One alert per conversation**, instead of one per message
- **New tab:** every ping since you last looked, each with its time
- **Sorting:** click any column heading
- Fixed the layout on a Mac, and a warning that didn't go away

| Your computer | Download |
|---|---|
| Windows | `WhoPinged-Windows.zip` |
| Mac with an M-series chip | `WhoPinged-Mac-Apple-silicon.zip` |
| Mac with an Intel chip | `WhoPinged-Mac-Intel.zip` |
| Arch or CachyOS | `whopinged-*.pkg.tar.zst`, installed with `sudo pacman -U`, or `whopinged` from the AUR |
| Other Linux | `whopinged-*.whl`, installed with pipx |

**Read the [install steps](https://github.com/BloodshedRomance/whopinged#install) first.** The Windows and Mac apps aren't signed, so your system will warn you the first time. On a Mac, WhoPinged also needs Full Disk Access, because macOS has no smaller permission for reading notifications. After an update, you may have to remove it from that list and add it again.

**What has been tested**
- **Linux:** real Discord pings, including server names
- **macOS:** real Discord pings; server names not confirmed yet
- **Windows:** the app starts and runs, but reading notifications hasn't been confirmed yet

If you hear pings but see no popups, open Discord > Settings > Appearance > Streamer Mode and turn off **Disable notifications**.

---

WhoPinged is an independent project. It is not affiliated with, endorsed by or sponsored by Discord. Discord is a trademark of Discord Inc.

See which server and channel that Discord ping came from.

**New in 0.2.1**
- **On a Mac, Full Disk Access is now optional.** Connecting to Discord is enough, and the warning goes away once you do
- Fixed pings that could be skipped on a Mac if its notifications couldn't be read for a moment
- A purple bell icon, and an **About WhoPinged** window
- Fixed the connect button being blank for two seconds

**New since 0.2.0 beta 1**
- **Server names:** [connect WhoPinged to Discord](https://github.com/BloodshedRomance/whopinged/blob/main/docs/connect-discord.md) to see `My Server > #general`
- **One alert per conversation**, instead of one per message
- **New tab:** every ping since you last looked, each with its time
- **Sorting:** click any column heading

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

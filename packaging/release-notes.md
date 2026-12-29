See which channel that Discord ping came from.

| Your computer | Download |
|---|---|
| Windows | `WhoPinged-Windows.zip` |
| Mac with an M-series chip | `WhoPinged-Mac-Apple-silicon.zip` |
| Mac with an Intel chip | `WhoPinged-Mac-Intel.zip` |
| Arch or CachyOS | `whopinged-*.pkg.tar.zst`, installed with `sudo pacman -U`, or `whopinged` from the AUR |
| Other Linux | `whopinged-*.whl`, installed with pipx |

**Read the [install steps](https://github.com/BloodshedRomance/whopinged/tree/v0.2.0-beta.1#install) first.** The Windows and Mac apps aren't signed, so your system will warn you the first time. On a Mac, WhoPinged also needs Full Disk Access, because macOS has no smaller permission for reading notifications.

**What has been tested**
- **Linux:** real Discord pings
- **macOS 15 and newer:** simulated notifications and sounds
- **Windows:** the app starts and runs, but reading notifications hasn't been confirmed yet

If you hear pings but see no popups, open Discord > Settings > Appearance > Streamer Mode and turn off **Disable notifications**.

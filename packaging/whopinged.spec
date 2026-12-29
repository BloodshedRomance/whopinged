# Build with: pyinstaller packaging/whopinged.spec
import sys

mac = sys.platform == "darwin"
hidden = [] if mac else [
    "winrt.windows.ui.notifications", "winrt.windows.ui.notifications.management",
    "winrt.windows.foundation", "winrt.windows.foundation.collections",
    "winrt.windows.applicationmodel", "pycaw.pycaw", "comtypes.stream"]
analysis = Analysis(
    ["launch.py"], pathex=[".."], hiddenimports=hidden,
    datas=[("../whopinged/icon.png", "whopinged"), ("../whopinged/icon.svg", "whopinged")])
pyz = PYZ(analysis.pure)


def program(name, console):
    return EXE(pyz, analysis.scripts, exclude_binaries=True, name=name, console=console,
               icon="../whopinged/icon.png")


# Windows programs either have a console or don't, so the terminal commands get their own.
programs = [program("WhoPinged", False)] + ([] if mac else [program("whopinged-cli", True)])
folder = COLLECT(*programs, analysis.binaries, analysis.datas, name="WhoPinged")
if mac:
    BUNDLE(folder, name="WhoPinged.app", icon="../whopinged/icon.png",
           bundle_identifier="io.github.bloodshedromance.whopinged",
           info_plist={"CFBundleShortVersionString": "0.3.0", "NSHighResolutionCapable": True})

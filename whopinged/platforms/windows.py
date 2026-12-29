"""Windows: the notification listener, and per-app audio sessions."""
import asyncio
import os
import subprocess
import time

from . import NoAccess, clean, is_discord, poll_sounds


def snapshot(listener, kinds):
    async def get():
        return list(await listener.get_notifications_async(kinds.TOAST))
    return asyncio.run(get())


def parse(notification, binding_name):
    """Return (app, title, body) for a Discord notification, otherwise None."""
    try:
        info = notification.app_info
        name, app_id = info.display_info.display_name, info.app_user_model_id
        if not is_discord(name, app_id):
            return None
        binding = notification.notification.visual.get_binding(binding_name)
        texts = [clean(t.text) for t in binding.get_text_elements()] if binding else []
    except (OSError, AttributeError):
        return None  # Some system notifications have no app or no text.
    return clean(name or app_id), texts[0] if texts else "", " ".join(texts[1:])


def popups():
    from winrt.windows.ui.notifications import KnownNotificationBindings, NotificationKinds
    from winrt.windows.ui.notifications.management import (
        UserNotificationListener, UserNotificationListenerAccessStatus)

    async def request():
        return await listener.request_access_async()

    try:
        listener = UserNotificationListener.current
        if asyncio.run(request()) != UserNotificationListenerAccessStatus.ALLOWED:
            raise NoAccess("Notification access is turned off in Windows settings.")
        binding = KnownNotificationBindings.toast_generic
        seen = {n.id for n in snapshot(listener, NotificationKinds)}
        while True:
            yield None  # Reading works.
            time.sleep(0.5)
            # The change event needs a packaged app, so compare snapshots.
            current = snapshot(listener, NotificationKinds)
            for notification in current:
                if notification.id not in seen:
                    ping = parse(notification, binding)
                    if ping:
                        yield *ping, notification.creation_time.timestamp()
            seen = {n.id for n in current}
    except OSError as error:
        raise NoAccess(str(error)) from error


def playing():
    from pycaw.pycaw import AudioUtilities
    names = set()
    for session in AudioUtilities.GetAllSessions():
        try:
            if session.State == 1 and session.Process and is_discord(session.Process.name()):
                names.add(clean(session.Process.name()))
        except Exception:  # The process can exit at any point here.
            continue
    return names


def sounds():
    import comtypes
    comtypes.CoInitialize()

    def safe():
        try:
            return playing()
        except (OSError, comtypes.COMError):  # No sound device right now.
            time.sleep(2)
            return set()
    yield from poll_sounds(safe)


def obs_running():
    result = subprocess.run(["tasklist", "/FI", "IMAGENAME eq obs64.exe", "/NH"],
                            capture_output=True, text=True, errors="replace",
                            creationflags=subprocess.CREATE_NO_WINDOW)
    return "obs64.exe" in result.stdout


def open_settings():
    os.startfile("ms-settings:privacy-notifications")

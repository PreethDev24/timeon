"""TimeOn desktop app: keep the screen awake while chosen apps are open."""

from __future__ import annotations

import sys
import threading
import time

import pystray
import webview

from paths import MAC_ICON, UI_INDEX, WINDOWS_ICON
from updater import apply_update, check_for_update, open_releases_page
from version import VERSION
from watcher import FILE_DIALOG_TYPES, TimeOnEngine, make_tray_image


class Api:
    def __init__(self, engine: TimeOnEngine) -> None:
        self._engine = engine
        self._window: webview.Window | None = None
        self._tray: pystray.Icon | None = None
        self._quitting = False

    def snapshot(self) -> dict:
        return self._engine.snapshot()

    def toggle_watch(self, path: str) -> dict:
        self._engine.toggle_watch(path)
        return self._engine.snapshot()

    def remove_watch(self, path: str) -> dict:
        self._engine.remove_watch(path)
        return self._engine.snapshot()

    def set_enabled(self, enabled: bool) -> dict:
        self._engine.set_enabled(bool(enabled))
        return self._engine.snapshot()

    def set_hold_now(self, hold_now: bool) -> dict:
        self._engine.set_hold_now(bool(hold_now))
        return self._engine.snapshot()

    def set_timer(self, minutes: int) -> dict:
        self._engine.set_timer(int(minutes or 0))
        return self._engine.snapshot()

    def set_power_mode(self, mode: str) -> dict:
        self._engine.set_power_mode(str(mode))
        return self._engine.snapshot()

    def set_battery_cutoff(self, enabled: bool, percent: int | None = None) -> dict:
        self._engine.set_battery_cutoff(bool(enabled), percent)
        return self._engine.snapshot()

    def set_theme(self, theme: str) -> dict:
        self._engine.set_theme(str(theme))
        return self._engine.snapshot()

    def set_auto_update(self, enabled: bool) -> dict:
        self._engine.set_auto_update(bool(enabled))
        return self._engine.snapshot()

    def set_app_rule(self, path: str, trigger: str) -> dict:
        self._engine.set_app_rule(path, str(trigger))
        return self._engine.snapshot()

    def save_preset(self, name: str) -> dict:
        self._engine.save_preset(str(name))
        return self._engine.snapshot()

    def apply_preset(self, preset_id: str) -> dict:
        self._engine.apply_preset(str(preset_id))
        return self._engine.snapshot()

    def delete_preset(self, preset_id: str) -> dict:
        self._engine.delete_preset(str(preset_id))
        return self._engine.snapshot()

    def check_update(self) -> dict:
        self._engine.set_update_status({"checking": True, "message": ""})
        result = check_for_update()
        result["checking"] = False
        if result.get("error"):
            result["message"] = "Could not check for updates."
        elif result.get("available"):
            result["message"] = f"TimeOn {result['latest']} is available."
        else:
            result["message"] = "TimeOn is up to date."
        self._engine.set_update_status(result)
        return self._engine.snapshot()

    def install_update(self) -> dict:
        status = self._engine.update_status()
        url = status.get("url") or ""
        if not status.get("available"):
            return self.check_update()
        result = apply_update(url)
        status["message"] = result.get("message") or ""
        self._engine.set_update_status(status)
        return self._engine.snapshot()

    def open_releases(self) -> dict:
        open_releases_page()
        return self._engine.snapshot()

    def browse_app(self) -> dict:
        if not self._window:
            return self._engine.snapshot()
        if sys.platform == "darwin":
            result = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                directory="/Applications",
                allow_multiple=False,
                file_types=FILE_DIALOG_TYPES,
            )
        else:
            result = self._window.create_file_dialog(
                webview.FileDialog.OPEN,
                allow_multiple=False,
                file_types=FILE_DIALOG_TYPES,
            )
        if result:
            self._engine.add_watch(result[0])
        return self._engine.snapshot()

    def minimize(self) -> None:
        if self._window:
            self._window.minimize()

    def close_window(self) -> None:
        if self._should_keep_running():
            self.hide_to_tray()
        else:
            self.quit_app()

    def hide_to_tray(self) -> None:
        if self._window:
            self._window.hide()

    def show_window(self) -> None:
        if self._window:
            self._window.show()
            self._window.restore()

    def quit_app(self) -> None:
        self._quitting = True
        self._engine.shutdown()
        if self._tray and sys.platform != "darwin":
            self._tray.stop()
        if self._window:
            self._window.destroy()

    def _should_keep_running(self) -> bool:
        snap = self._engine.snapshot()
        if self._quitting or not snap.get("enabled"):
            return False
        return bool(snap["watching"] or snap.get("holdNow") or snap.get("timerActive"))

    def on_closing(self) -> bool:
        if self._quitting:
            return True
        if self._should_keep_running():
            self.hide_to_tray()
            return False
        self._engine.shutdown()
        if self._tray and sys.platform != "darwin":
            self._tray.stop()
        return True


def _apply_tray_state(icon: pystray.Icon, holding: bool) -> None:
    icon.icon = make_tray_image(holding)
    icon.title = "TimeOn — holding screen awake" if holding else "TimeOn"


def _schedule_tray_update(icon: pystray.Icon, holding: bool) -> None:
    if sys.platform == "darwin":
        try:
            from PyObjCTools import AppHelper

            AppHelper.callAfter(_apply_tray_state, icon, holding)
            return
        except Exception:
            pass
    _apply_tray_state(icon, holding)


def create_tray(api: Api) -> pystray.Icon:
    def on_show(icon, _item):
        api.show_window()

    def on_hold(icon, _item):
        snap = api.snapshot()
        api.set_hold_now(not snap.get("holdNow"))

    def on_pause(icon, _item):
        snap = api.snapshot()
        api.set_enabled(not snap.get("enabled"))

    def on_quit(icon, _item):
        api.quit_app()

    menu = pystray.Menu(
        pystray.MenuItem("Open TimeOn", on_show, default=True),
        pystray.MenuItem("Hold now", on_hold),
        pystray.MenuItem("Pause or resume holds", on_pause),
        pystray.MenuItem("Quit", on_quit),
    )
    icon = pystray.Icon("TimeOn", make_tray_image(False), "TimeOn", menu)
    api._tray = icon

    def refresh_icon() -> None:
        while not api._quitting:
            holding = api.snapshot()["holding"]
            _schedule_tray_update(icon, holding)
            threading.Event().wait(2)

    threading.Thread(target=refresh_icon, name="TimeOnTrayRefresh", daemon=True).start()
    return icon


def _window_icon() -> str | None:
    if sys.platform == "darwin" and MAC_ICON.exists():
        return str(MAC_ICON)
    if WINDOWS_ICON.exists():
        return str(WINDOWS_ICON)
    return None


def _set_windows_app_id() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PreethDev24.TimeOn")


def _apply_windows_window_icon() -> None:
    if sys.platform != "win32" or not WINDOWS_ICON.exists():
        return
    import ctypes

    user32 = ctypes.windll.user32
    image_icon = 1
    lr_loadfromfile = 0x0010
    wm_seticon = 0x0080
    icon_small = 0
    icon_big = 1
    hwnd = user32.FindWindowW(None, "TimeOn")
    if not hwnd:
        return
    path = str(WINDOWS_ICON)
    small = user32.LoadImageW(None, path, image_icon, 16, 16, lr_loadfromfile)
    big = user32.LoadImageW(None, path, image_icon, 32, 32, lr_loadfromfile)
    if small:
        user32.SendMessageW(hwnd, wm_seticon, icon_small, small)
    if big:
        user32.SendMessageW(hwnd, wm_seticon, icon_big, big)


def _start_update_check(engine: TimeOnEngine) -> None:
    def worker() -> None:
        time.sleep(1.5)
        snap = engine.snapshot()
        if not snap.get("autoUpdate"):
            return
        engine.set_update_status({"checking": True})
        result = check_for_update()
        result["checking"] = False
        if result.get("available"):
            result["message"] = f"TimeOn {result['latest']} is available."
        engine.set_update_status(result)

    threading.Thread(target=worker, name="TimeOnUpdateCheck", daemon=True).start()


def main() -> None:
    _set_windows_app_id()
    engine = TimeOnEngine()
    api = Api(engine)
    window = webview.create_window(
        "TimeOn",
        UI_INDEX.as_uri(),
        js_api=api,
        width=1180,
        height=820,
        min_size=(980, 700),
        frameless=False,
        easy_drag=False,
        background_color="#14110D",
    )
    api._window = window
    window.events.closing += api.on_closing

    def on_shown() -> None:
        _apply_windows_window_icon()

    window.events.shown += on_shown

    tray = create_tray(api)
    _start_update_check(engine)
    if sys.platform == "darwin":
        # Cocoa requires the GUI on the main thread, so the menu-bar icon is detached.
        tray.run_detached()
        webview.start(icon=_window_icon())
    else:
        threading.Thread(target=tray.run, name="TimeOnTray", daemon=True).start()
        webview.start(gui="edgechromium", icon=_window_icon())

    api._quitting = True
    engine.shutdown()
    if api._tray:
        api._tray.stop()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.stderr.write(f"TimeOn failed to start: {exc}\n")
        raise

"""TimeOn desktop app: keep the screen awake while chosen apps are open."""

from __future__ import annotations

import sys
import threading

import pystray
import webview

from paths import MAC_ICON, UI_INDEX, WINDOWS_ICON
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
        return bool(snap["watching"]) and not self._quitting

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

    def on_quit(icon, _item):
        api.quit_app()

    menu = pystray.Menu(
        pystray.MenuItem("Open TimeOn", on_show, default=True),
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


def main() -> None:
    engine = TimeOnEngine()
    api = Api(engine)
    window = webview.create_window(
        "TimeOn",
        UI_INDEX.as_uri(),
        js_api=api,
        width=1040,
        height=740,
        min_size=(900, 640),
        frameless=False,
        easy_drag=True,
        background_color="#14110D",
    )
    api._window = window
    window.events.closing += api.on_closing

    tray = create_tray(api)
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

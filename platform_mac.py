"""macOS app listing, icons, and display keep-awake."""

from __future__ import annotations

import base64
import io
import os
import plistlib
import subprocess
import threading
from pathlib import Path

import psutil
from PIL import Image

SKIP_NAMES = {
    "TimeOn",
    "loginwindow",
    "Window Server",
    "Dock",
    "SystemUIServer",
    "Control Center",
    "Notification Center",
    "Spotlight",
    "universalaccessd",
}

FILE_DIALOG_TYPES = ("Applications (*.app)",)


def normalize_path(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def canonicalize_watch_path(path: str) -> str:
    current = Path(path).expanduser().resolve()
    for candidate in [current, *current.parents]:
        if candidate.suffix == ".app":
            return str(candidate)
    return str(current)


def _plist_name(app_path: str) -> str | None:
    info = Path(app_path) / "Contents" / "Info.plist"
    if not info.exists():
        return None
    try:
        data = plistlib.loads(info.read_bytes())
    except (OSError, plistlib.InvalidFileException):
        return None
    for key in ("CFBundleDisplayName", "CFBundleName"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def friendly_name(path: str, fallback_title: str = "") -> str:
    name = _plist_name(path)
    if name:
        return name
    if fallback_title:
        return fallback_title
    stem = Path(path).stem
    return stem[:-4] if stem.endswith(".app") else stem


def _ns_image_to_png(image) -> bytes | None:
    try:
        tiff = image.TIFFRepresentation()
        if tiff is None:
            return None
        raw = bytes(tiff)
        picture = Image.open(io.BytesIO(raw)).convert("RGBA")
        picture.thumbnail((32, 32), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        picture.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception:
        return None


def icon_data_url(path: str) -> str:
    try:
        from AppKit import NSWorkspace
    except ImportError:
        return ""
    try:
        image = NSWorkspace.sharedWorkspace().iconForFile_(path)
        png = _ns_image_to_png(image)
        if not png:
            return ""
        encoded = base64.b64encode(png).decode("ascii")
        return f"data:image/png;base64,{encoded}"
    except Exception:
        return ""


def _bundle_path_for_app(app) -> str | None:
    bundle = app.bundleURL()
    if bundle is not None:
        path = str(bundle.path())
        if path:
            return path
    executable = app.executableURL()
    if executable is None:
        return None
    return canonicalize_watch_path(str(executable.path()))


def list_windowed_apps() -> list[dict]:
    try:
        from AppKit import NSApplicationActivationPolicyRegular, NSWorkspace
    except ImportError:
        return _list_apps_fallback()

    found: dict[str, dict] = {}
    my_pid = os.getpid()
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        try:
            if app.processIdentifier() == my_pid:
                continue
            if app.activationPolicy() != NSApplicationActivationPolicyRegular:
                continue
            name = str(app.localizedName() or "")
            if name in SKIP_NAMES:
                continue
            path = _bundle_path_for_app(app)
            if not path:
                continue
            key = normalize_path(path)
            found[key] = {
                "path": path,
                "process": Path(path).name,
                "title": name,
                "name": name or friendly_name(path),
                "titles": [name] if name else [],
            }
        except Exception:
            continue
    apps = list(found.values())
    apps.sort(key=lambda item: item["name"].lower())
    return apps


def _list_apps_fallback() -> list[dict]:
    found: dict[str, dict] = {}
    my_pid = os.getpid()
    for proc in psutil.process_iter(["pid", "exe", "name"]):
        try:
            if proc.info.get("pid") == my_pid:
                continue
            exe = proc.info.get("exe") or ""
            if ".app/Contents/MacOS/" not in exe.replace("\\", "/"):
                continue
            path = canonicalize_watch_path(exe)
            name = friendly_name(path, proc.info.get("name") or "")
            if name in SKIP_NAMES:
                continue
            found[normalize_path(path)] = {
                "path": path,
                "process": Path(path).name,
                "title": name,
                "name": name,
                "titles": [name],
            }
        except (psutil.Error, OSError):
            continue
    apps = list(found.values())
    apps.sort(key=lambda item: item["name"].lower())
    return apps


def path_is_running(watched: str, exe: str | None, name: str | None) -> bool:
    watched_path = canonicalize_watch_path(watched)
    watched_key = normalize_path(watched_path)
    if exe:
        exe_key = normalize_path(exe)
        if exe_key == watched_key:
            return True
        bundle = canonicalize_watch_path(exe)
        if normalize_path(bundle) == watched_key:
            return True
        prefix = watched_key.rstrip("\\/") + os.sep
        if exe_key.startswith(prefix):
            return True
    watched_name = Path(watched_path).stem.lower()
    return bool(name) and name.lower() in {watched_name, Path(watched_path).name.lower()}


def running_paths(paths: list[str]) -> set[str]:
    wanted = [path for path in paths if path]
    if not wanted:
        return set()
    open_keys: set[str] = set()
    for proc in psutil.process_iter(["exe", "name"]):
        try:
            exe = proc.info.get("exe")
            name = proc.info.get("name")
        except (psutil.Error, OSError):
            continue
        for path in wanted:
            if path_is_running(path, exe, name):
                open_keys.add(normalize_path(canonicalize_watch_path(path)))
    return open_keys


def battery_status() -> dict:
    try:
        output = subprocess.check_output(["pmset", "-g", "batt"], text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return {"onBattery": False, "percent": None}
    on_battery = "Battery Power" in output
    percent = None
    for token in output.replace(";", " ").split():
        if token.endswith("%"):
            digits = token[:-1]
            if digits.isdigit():
                percent = int(digits)
                break
    return {"onBattery": on_battery, "percent": percent}


def foreground_path() -> str:
    try:
        from AppKit import NSWorkspace
    except ImportError:
        return ""
    try:
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            return ""
        return _bundle_path_for_app(app) or ""
    except Exception:
        return ""


def path_matches_foreground(watched: str, foreground: str) -> bool:
    if not watched or not foreground:
        return False
    watched_path = canonicalize_watch_path(watched)
    foreground_path_value = canonicalize_watch_path(foreground)
    if normalize_path(watched_path) == normalize_path(foreground_path_value):
        return True
    return Path(watched_path).name.lower() == Path(foreground_path_value).name.lower()


def _caffeinate_args(mode: str) -> list[str]:
    if mode == "display":
        return ["caffeinate", "-d"]
    if mode == "sleep":
        return ["caffeinate", "-ims"]
    return ["caffeinate", "-dims"]


class PowerGuard:
    """Uses the built-in macOS caffeinate tool to keep the display awake."""

    def __init__(self) -> None:
        self._want = False
        self._mode = "both"
        self._running_mode = ""
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="TimeOnPower", daemon=True)
        self._thread.start()

    def set_awake(self, awake: bool, mode: str = "both") -> None:
        mode = mode if mode in {"display", "sleep", "both"} else "both"
        with self._lock:
            changed = self._want != awake or self._mode != mode
            self._want = awake
            self._mode = mode
        if changed:
            self._event.set()

    def stop(self) -> None:
        self._stop.set()
        self.set_awake(False)
        self._event.set()

    def _stop_proc(self) -> None:
        if self._proc is None:
            return
        self._proc.terminate()
        try:
            self._proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            self._proc.kill()
        self._proc = None
        self._running_mode = ""

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._event.wait(timeout=20)
            self._event.clear()
            with self._lock:
                want = self._want
                mode = self._mode
            alive = self._proc is not None and self._proc.poll() is None
            if want and alive and self._running_mode == mode:
                continue
            if want:
                self._stop_proc()
                self._proc = subprocess.Popen(
                    _caffeinate_args(mode),
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                self._running_mode = mode
            else:
                self._stop_proc()


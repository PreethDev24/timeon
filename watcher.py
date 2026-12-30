"""Windows process watching and display keep-awake for TimeOn."""

from __future__ import annotations

import base64
import ctypes
import io
import json
import os
import threading
import time
from ctypes import wintypes
from pathlib import Path

import psutil
from PIL import Image

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
gdi32 = ctypes.windll.gdi32
shell32 = ctypes.windll.shell32
dwmapi = ctypes.windll.dwmapi
version = ctypes.windll.version

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

DWMWA_CLOAKED = 14
GWL_EXSTYLE = -20
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
GW_OWNER = 4
SHGFI_ICON = 0x000000100
SHGFI_LARGEICON = 0x000000000
DI_NORMAL = 0x0003
BI_RGB = 0

EnumWindowsProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

SKIP_PROCS = {
    "dwm.exe",
    "ctfmon.exe",
    "textinputhost.exe",
    "searchhost.exe",
    "shellexperiencehost.exe",
    "startmenuexperiencehost.exe",
    "nvidia overlay.exe",
    "nvcontainer.exe",
    "runtimebroker.exe",
    "lockapp.exe",
    "applicationframehost.exe",
    "cua-driver.exe",
    "widgetboard.exe",
    "widgets.exe",
    "systemsettings.exe",
}

SKIP_CLASSES = {
    "Progman",
    "WorkerW",
    "Shell_TrayWnd",
    "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow",
    "ForegroundStaging",
    "DummyDWMListenerWindow",
    "EdgeUiInputTopWndClass",
    "NotifyIconOverflowWindow",
}

CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / "TimeOn"
CONFIG_PATH = CONFIG_DIR / "state.json"


class SHFILEINFO(ctypes.Structure):
    _fields_ = [
        ("hIcon", wintypes.HICON),
        ("iIcon", ctypes.c_int),
        ("dwAttributes", wintypes.DWORD),
        ("szDisplayName", wintypes.WCHAR * 260),
        ("szTypeName", wintypes.WCHAR * 80),
    ]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wintypes.DWORD),
        ("biWidth", wintypes.LONG),
        ("biHeight", wintypes.LONG),
        ("biPlanes", wintypes.WORD),
        ("biBitCount", wintypes.WORD),
        ("biCompression", wintypes.DWORD),
        ("biSizeImage", wintypes.DWORD),
        ("biXPelsPerMeter", wintypes.LONG),
        ("biYPelsPerMeter", wintypes.LONG),
        ("biClrUsed", wintypes.DWORD),
        ("biClrImportant", wintypes.DWORD),
    ]


class BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", BITMAPINFOHEADER), ("bmiColors", wintypes.DWORD * 3)]


def _norm(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def _window_title(hwnd: int) -> str:
    length = user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value.strip()


def _is_cloaked(hwnd: int) -> bool:
    cloaked = wintypes.DWORD()
    dwmapi.DwmGetWindowAttribute(
        hwnd, DWMWA_CLOAKED, ctypes.byref(cloaked), ctypes.sizeof(cloaked)
    )
    return bool(cloaked.value)


def _is_taskbar_window(hwnd: int) -> bool:
    visible = bool(user32.IsWindowVisible(hwnd))
    iconic = bool(user32.IsIconic(hwnd))
    if not visible and not iconic:
        return False
    if _is_cloaked(hwnd):
        return False
    ex = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    owner = user32.GetWindow(hwnd, GW_OWNER)
    if owner and not (ex & WS_EX_APPWINDOW):
        return False
    if (ex & WS_EX_TOOLWINDOW) and not (ex & WS_EX_APPWINDOW):
        return False
    cls = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, cls, 256)
    if cls.value in SKIP_CLASSES:
        return False
    return bool(_window_title(hwnd) or iconic or visible)


def _query_version_string(path: str, key: str) -> str | None:
    size = version.GetFileVersionInfoSizeW(path, None)
    if not size:
        return None
    data = ctypes.create_string_buffer(size)
    if not version.GetFileVersionInfoW(path, 0, size, data):
        return None

    trans_ptr = ctypes.c_void_p()
    trans_len = wintypes.UINT()
    if not version.VerQueryValueW(
        data, r"\VarFileInfo\Translation", ctypes.byref(trans_ptr), ctypes.byref(trans_len)
    ):
        langs = ["040904B0", "040904E4", "000004B0"]
    else:
        raw = ctypes.cast(trans_ptr, ctypes.POINTER(wintypes.WORD))
        langs = []
        count = max(trans_len.value // 4, 1)
        for i in range(count):
            lang = raw[i * 2]
            codepage = raw[i * 2 + 1]
            langs.append(f"{lang:04X}{codepage:04X}")
        langs.extend(["040904B0", "040904E4"])

    value_ptr = ctypes.c_void_p()
    value_len = wintypes.UINT()
    for lang in langs:
        sub = rf"\StringFileInfo\{lang}\{key}"
        if version.VerQueryValueW(
            data, sub, ctypes.byref(value_ptr), ctypes.byref(value_len)
        ) and value_ptr.value:
            text = ctypes.wstring_at(value_ptr.value).strip()
            if text:
                return text
    return None


def friendly_name(path: str, fallback_title: str = "") -> str:
    for key in ("FileDescription", "ProductName"):
        name = _query_version_string(path, key)
        if name and name.lower() not in {"application", "setup"}:
            return name
    if fallback_title:
        cleaned = fallback_title.split(" - ")[-1].strip() or fallback_title
        if cleaned:
            return cleaned
    return Path(path).stem


def _hicon_to_image(hicon: int, size: int = 32) -> Image.Image | None:
    hdc = user32.GetDC(0)
    if not hdc:
        return None
    hdc_mem = gdi32.CreateCompatibleDC(hdc)
    hbmp = gdi32.CreateCompatibleBitmap(hdc, size, size)
    old = gdi32.SelectObject(hdc_mem, hbmp)
    try:
        brush = gdi32.CreateSolidBrush(0x00000000)
        rect = wintypes.RECT(0, 0, size, size)
        user32.FillRect(hdc_mem, ctypes.byref(rect), brush)
        gdi32.DeleteObject(brush)
        user32.DrawIconEx(hdc_mem, 0, 0, hicon, size, size, 0, None, DI_NORMAL)

        bmi = BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = size
        bmi.bmiHeader.biHeight = -size
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = BI_RGB
        buf = ctypes.create_string_buffer(size * size * 4)
        gdi32.GetDIBits(hdc_mem, hbmp, 0, size, buf, ctypes.byref(bmi), 0)
        image = Image.frombuffer("RGBA", (size, size), buf, "raw", "BGRA", 0, 1).copy()
        extrema = image.getextrema()
        if extrema[3] == (0, 0):
            rgb = image.convert("RGB")
            alpha = Image.new("L", image.size, 255)
            image = Image.merge("RGBA", (*rgb.split(), alpha))
        return image
    finally:
        gdi32.SelectObject(hdc_mem, old)
        gdi32.DeleteObject(hbmp)
        gdi32.DeleteDC(hdc_mem)
        user32.ReleaseDC(0, hdc)


def icon_data_url(path: str) -> str:
    info = SHFILEINFO()
    result = shell32.SHGetFileInfoW(
        path, 0, ctypes.byref(info), ctypes.sizeof(info), SHGFI_ICON | SHGFI_LARGEICON
    )
    if not result or not info.hIcon:
        return ""
    try:
        image = _hicon_to_image(info.hIcon, 32)
        if image is None:
            return ""
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return f"data:image/png;base64,{encoded}"
    finally:
        user32.DestroyIcon(info.hIcon)


def list_windowed_apps() -> list[dict]:
    found: dict[str, dict] = {}

    def callback(hwnd, _lparam):
        if not _is_taskbar_window(hwnd):
            return True
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        try:
            proc = psutil.Process(pid.value)
            exe = proc.exe()
            pname = proc.name()
        except (psutil.Error, OSError):
            return True
        if pid.value == os.getpid() or not exe or pname.lower() in SKIP_PROCS:
            return True
        key = _norm(exe)
        title = _window_title(hwnd)
        current = found.get(key)
        if current is None:
            found[key] = {
                "path": exe,
                "process": pname,
                "title": title,
                "titles": [title] if title else [],
            }
        elif title and title not in current["titles"]:
            current["titles"].append(title)
            if not current["title"]:
                current["title"] = title
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    apps = []
    for item in found.values():
        item["name"] = friendly_name(item["path"], item["title"])
        apps.append(item)
    apps.sort(key=lambda app: app["name"].lower())
    return apps


def running_paths(paths: list[str]) -> set[str]:
    wanted = {_norm(path): path for path in paths if path}
    if not wanted:
        return set()
    open_keys: set[str] = set()
    wanted_names = {Path(path).name.lower(): key for key, path in wanted.items()}
    for proc in psutil.process_iter(["exe", "name"]):
        try:
            exe = proc.info.get("exe")
            name = (proc.info.get("name") or "").lower()
        except (psutil.Error, OSError):
            continue
        if exe:
            key = _norm(exe)
            if key in wanted:
                open_keys.add(key)
                continue
        if name in wanted_names:
            open_keys.add(wanted_names[name])
    return open_keys


class PowerGuard:
    """Keeps SetThreadExecutionState calls on one dedicated thread."""

    def __init__(self) -> None:
        self._want = False
        self._lock = threading.Lock()
        self._event = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="TimeOnPower", daemon=True)
        self._thread.start()

    def set_awake(self, awake: bool) -> None:
        with self._lock:
            changed = self._want != awake
            self._want = awake
        if changed:
            self._event.set()

    def stop(self) -> None:
        self._stop.set()
        self.set_awake(False)
        self._event.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._event.wait(timeout=25)
            self._event.clear()
            with self._lock:
                want = self._want
            if want:
                kernel32.SetThreadExecutionState(
                    ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
                )
            else:
                kernel32.SetThreadExecutionState(ES_CONTINUOUS)


class TimeOnEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.enabled = True
        self.watched: list[str] = []
        self._icons: dict[str, str] = {}
        self._power = PowerGuard()
        self._holding = False
        self._open_watched: list[str] = []
        self._stop = threading.Event()
        self._load()
        self._thread = threading.Thread(target=self._watch_loop, name="TimeOnWatch", daemon=True)
        self._thread.start()

    def _load(self) -> None:
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        watched = data.get("watched") or []
        self.watched = [str(path) for path in watched if isinstance(path, str)]
        self.enabled = bool(data.get("enabled", True))

    def _save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        payload = {"watched": self.watched, "enabled": self.enabled}
        CONFIG_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def _icon(self, path: str) -> str:
        key = _norm(path)
        cached = self._icons.get(key)
        if cached is not None:
            return cached
        try:
            value = icon_data_url(path) if os.path.exists(path) else ""
        except OSError:
            value = ""
        self._icons[key] = value
        return value

    def set_enabled(self, enabled: bool) -> None:
        with self._lock:
            self.enabled = bool(enabled)
            self._save()
        self._refresh_power()

    def toggle_watch(self, path: str) -> None:
        path = os.path.abspath(path)
        key = _norm(path)
        with self._lock:
            existing = [_norm(item) for item in self.watched]
            if key in existing:
                self.watched = [item for item in self.watched if _norm(item) != key]
            else:
                self.watched.append(path)
                self.enabled = True
            self._save()
        self._refresh_power()

    def add_watch(self, path: str) -> None:
        path = os.path.abspath(path)
        key = _norm(path)
        with self._lock:
            if key not in {_norm(item) for item in self.watched}:
                self.watched.append(path)
                self.enabled = True
                self._save()
        self._refresh_power()

    def remove_watch(self, path: str) -> None:
        key = _norm(path)
        with self._lock:
            self.watched = [item for item in self.watched if _norm(item) != key]
            self._save()
        self._refresh_power()

    def _refresh_power(self) -> None:
        with self._lock:
            enabled = self.enabled
            watched = list(self.watched)
        open_keys = running_paths(watched)
        open_paths = [path for path in watched if _norm(path) in open_keys]
        holding = enabled and bool(open_paths)
        self._open_watched = open_paths
        self._holding = holding
        self._power.set_awake(holding)

    def _watch_loop(self) -> None:
        while not self._stop.is_set():
            self._refresh_power()
            self._stop.wait(1.0)

    def snapshot(self) -> dict:
        apps = list_windowed_apps()
        with self._lock:
            watched = list(self.watched)
            enabled = self.enabled
        watched_keys = {_norm(path) for path in watched}
        open_keys = running_paths(watched + [app["path"] for app in apps])

        catalog = []
        seen = set()
        for app in apps:
            key = _norm(app["path"])
            seen.add(key)
            catalog.append(
                {
                    "path": app["path"],
                    "name": app["name"],
                    "title": app["title"],
                    "process": app["process"],
                    "open": True,
                    "watched": key in watched_keys,
                    "icon": self._icon(app["path"]),
                }
            )

        watching = []
        for path in watched:
            key = _norm(path)
            match = next((app for app in apps if _norm(app["path"]) == key), None)
            name = match["name"] if match else friendly_name(path)
            title = match["title"] if match else ""
            watching.append(
                {
                    "path": path,
                    "name": name,
                    "title": title,
                    "process": Path(path).name,
                    "open": key in open_keys,
                    "watched": True,
                    "icon": self._icon(path),
                }
            )
            if key not in seen:
                catalog.append(
                    {
                        "path": path,
                        "name": name,
                        "title": title or "Not running right now",
                        "process": Path(path).name,
                        "open": key in open_keys,
                        "watched": True,
                        "icon": self._icon(path),
                    }
                )

        open_names = [item["name"] for item in watching if item["open"]]
        holding = enabled and bool(open_names)
        return {
            "enabled": enabled,
            "holding": holding,
            "watching": watching,
            "apps": catalog,
            "openNames": open_names,
        }

    def shutdown(self) -> None:
        self._stop.set()
        self._power.stop()


def make_tray_image(holding: bool) -> Image.Image:
    logo_path = Path(__file__).resolve().parent / "assets" / "logo.png"
    if logo_path.exists():
        image = Image.open(logo_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
        if not holding:
            dim = Image.new("RGBA", image.size, (20, 16, 12, 70))
            image = Image.alpha_composite(image, dim)
        return image

    size = 64
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    pixels = image.load()
    cx = cy = size / 2
    for y in range(size):
        for x in range(size):
            dx = x + 0.5 - cx
            dy = y + 0.5 - cy
            dist = (dx * dx + dy * dy) ** 0.5
            if dist <= 28:
                pixels[x, y] = (22, 18, 14, 255)
            if holding and dist <= 16:
                glow = max(0, 1 - dist / 16)
                pixels[x, y] = (
                    int(232 + 20 * glow),
                    int(150 + 50 * glow),
                    int(42 + 20 * glow),
                    255,
                )
            elif not holding and 10 <= dist <= 16:
                pixels[x, y] = (168, 148, 118, 255)
    return image

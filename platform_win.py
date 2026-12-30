"""Windows app listing, icons, and display keep-awake."""

from __future__ import annotations

import base64
import ctypes
import io
import os
import threading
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


def normalize_path(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def canonicalize_watch_path(path: str) -> str:
    return os.path.abspath(path)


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
        key = normalize_path(exe)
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


def path_is_running(watched: str, exe: str | None, name: str | None) -> bool:
    watched_key = normalize_path(watched)
    if exe and normalize_path(exe) == watched_key:
        return True
    return bool(name) and name.lower() == Path(watched).name.lower()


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
                open_keys.add(normalize_path(path))
    return open_keys


class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", wintypes.BYTE),
        ("BatteryFlag", wintypes.BYTE),
        ("BatteryLifePercent", wintypes.BYTE),
        ("SystemStatusFlag", wintypes.BYTE),
        ("BatteryLifeTime", wintypes.DWORD),
        ("BatteryFullLifeTime", wintypes.DWORD),
    ]


def battery_status() -> dict:
    status = SYSTEM_POWER_STATUS()
    if not kernel32.GetSystemPowerStatus(ctypes.byref(status)):
        return {"onBattery": False, "percent": None}
    percent = None if status.BatteryLifePercent == 255 else int(status.BatteryLifePercent)
    on_battery = status.ACLineStatus == 0
    return {"onBattery": on_battery, "percent": percent}


def foreground_path() -> str:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).exe() or ""
    except (psutil.Error, OSError):
        return ""


def path_matches_foreground(watched: str, foreground: str) -> bool:
    if not watched or not foreground:
        return False
    if normalize_path(watched) == normalize_path(foreground):
        return True
    return Path(watched).name.lower() == Path(foreground).name.lower()


class PowerGuard:
    """Keeps SetThreadExecutionState calls on one dedicated thread."""

    def __init__(self) -> None:
        self._want = False
        self._mode = "both"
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

    def _flags(self, mode: str) -> int:
        flags = ES_CONTINUOUS
        if mode in {"sleep", "both"}:
            flags |= ES_SYSTEM_REQUIRED
        if mode in {"display", "both"}:
            flags |= ES_DISPLAY_REQUIRED
        return flags

    def _loop(self) -> None:
        while not self._stop.is_set():
            self._event.wait(timeout=25)
            self._event.clear()
            with self._lock:
                want = self._want
                mode = self._mode
            if want:
                kernel32.SetThreadExecutionState(self._flags(mode))
            else:
                kernel32.SetThreadExecutionState(ES_CONTINUOUS)


FILE_DIALOG_TYPES = ("Applications (*.exe)",)

"""Cross-platform process watching and display keep-awake for TimeOn."""

from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

from PIL import Image

from paths import LOGO_PNG, config_dir

if sys.platform == "win32":
    from platform_win import (
        FILE_DIALOG_TYPES,
        PowerGuard,
        canonicalize_watch_path,
        friendly_name,
        icon_data_url,
        list_windowed_apps,
        normalize_path,
        running_paths,
    )
elif sys.platform == "darwin":
    from platform_mac import (
        FILE_DIALOG_TYPES,
        PowerGuard,
        canonicalize_watch_path,
        friendly_name,
        icon_data_url,
        list_windowed_apps,
        normalize_path,
        running_paths,
    )
else:
    raise SystemExit("TimeOn currently supports Windows and macOS.")

CONFIG_DIR = config_dir()
CONFIG_PATH = CONFIG_DIR / "state.json"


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
        key = normalize_path(path)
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
        path = canonicalize_watch_path(path)
        key = normalize_path(path)
        with self._lock:
            existing = [normalize_path(item) for item in self.watched]
            if key in existing:
                self.watched = [item for item in self.watched if normalize_path(item) != key]
            else:
                self.watched.append(path)
                self.enabled = True
            self._save()
        self._refresh_power()

    def add_watch(self, path: str) -> None:
        path = canonicalize_watch_path(path)
        key = normalize_path(path)
        with self._lock:
            if key not in {normalize_path(item) for item in self.watched}:
                self.watched.append(path)
                self.enabled = True
                self._save()
        self._refresh_power()

    def remove_watch(self, path: str) -> None:
        key = normalize_path(canonicalize_watch_path(path))
        with self._lock:
            self.watched = [item for item in self.watched if normalize_path(item) != key]
            self._save()
        self._refresh_power()

    def _refresh_power(self) -> None:
        with self._lock:
            enabled = self.enabled
            watched = list(self.watched)
        open_keys = running_paths(watched)
        open_paths = [path for path in watched if normalize_path(path) in open_keys]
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
        watched_keys = {normalize_path(path) for path in watched}
        open_keys = running_paths(watched + [app["path"] for app in apps])

        catalog = []
        seen = set()
        for app in apps:
            key = normalize_path(app["path"])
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
            key = normalize_path(path)
            match = next((app for app in apps if normalize_path(app["path"]) == key), None)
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
    if LOGO_PNG.exists():
        image = Image.open(LOGO_PNG).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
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

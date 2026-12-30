"""Cross-platform process watching and display keep-awake for TimeOn."""

from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

from PIL import Image

from paths import LOGO_PNG, config_dir
from version import VERSION

if sys.platform == "win32":
    from platform_win import (
        FILE_DIALOG_TYPES,
        PowerGuard,
        battery_status,
        canonicalize_watch_path,
        foreground_path,
        friendly_name,
        icon_data_url,
        list_windowed_apps,
        normalize_path,
        path_matches_foreground,
        running_paths,
    )
elif sys.platform == "darwin":
    from platform_mac import (
        FILE_DIALOG_TYPES,
        PowerGuard,
        battery_status,
        canonicalize_watch_path,
        foreground_path,
        friendly_name,
        icon_data_url,
        list_windowed_apps,
        normalize_path,
        path_matches_foreground,
        running_paths,
    )
else:
    raise SystemExit("TimeOn currently supports Windows and macOS.")

CONFIG_DIR = config_dir()
CONFIG_PATH = CONFIG_DIR / "state.json"
POWER_MODES = {"display", "sleep", "both"}
THEMES = {"dark", "light"}
TRIGGERS = {"running", "focused"}


class TimeOnEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.enabled = True
        self.watched: list[str] = []
        self.hold_now = False
        self.timer_ends_at: float | None = None
        self.power_mode = "both"
        self.battery_cutoff_enabled = False
        self.battery_cutoff_percent = 20
        self.theme = "dark"
        self.auto_update = True
        self.presets: list[dict] = []
        self.rules: dict[str, str] = {}
        self._icons: dict[str, str] = {}
        self._power = PowerGuard()
        self._holding = False
        self._open_watched: list[str] = []
        self._stop = threading.Event()
        self._update = {
            "current": VERSION,
            "latest": VERSION,
            "available": False,
            "url": "",
            "asset": "",
            "error": "",
            "checking": False,
            "message": "",
        }
        self._load()
        self._thread = threading.Thread(target=self._watch_loop, name="TimeOnWatch", daemon=True)
        self._thread.start()

    def _rule_for(self, path: str) -> str:
        trigger = self.rules.get(normalize_path(path), "running")
        return trigger if trigger in TRIGGERS else "running"

    def _load(self) -> None:
        try:
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        watched = data.get("watched") or []
        self.watched = [str(path) for path in watched if isinstance(path, str)]
        self.enabled = bool(data.get("enabled", True))
        self.hold_now = bool(data.get("holdNow", False))
        timer_ends = data.get("timerEndsAt")
        self.timer_ends_at = float(timer_ends) if isinstance(timer_ends, (int, float)) else None
        if self.timer_ends_at is not None and self.timer_ends_at <= time.time():
            self.timer_ends_at = None
        mode = str(data.get("powerMode") or "both")
        self.power_mode = mode if mode in POWER_MODES else "both"
        self.battery_cutoff_enabled = bool(data.get("batteryCutoffEnabled", False))
        try:
            percent = int(data.get("batteryCutoffPercent", 20))
        except (TypeError, ValueError):
            percent = 20
        self.battery_cutoff_percent = min(90, max(5, percent))
        theme = str(data.get("theme") or "dark")
        self.theme = theme if theme in THEMES else "dark"
        self.auto_update = bool(data.get("autoUpdate", True))
        presets = data.get("presets") or []
        cleaned = []
        for preset in presets:
            if not isinstance(preset, dict):
                continue
            name = str(preset.get("name") or "").strip()
            paths = [str(path) for path in (preset.get("paths") or []) if isinstance(path, str)]
            if name:
                cleaned.append(
                    {
                        "id": str(preset.get("id") or uuid.uuid4()),
                        "name": name[:40],
                        "paths": paths,
                    }
                )
        self.presets = cleaned
        rules = data.get("rules") or {}
        if isinstance(rules, dict):
            self.rules = {
                str(key): value
                for key, value in rules.items()
                if isinstance(key, str) and value in TRIGGERS
            }

    def _save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "watched": self.watched,
            "enabled": self.enabled,
            "holdNow": self.hold_now,
            "timerEndsAt": self.timer_ends_at,
            "powerMode": self.power_mode,
            "batteryCutoffEnabled": self.battery_cutoff_enabled,
            "batteryCutoffPercent": self.battery_cutoff_percent,
            "theme": self.theme,
            "autoUpdate": self.auto_update,
            "presets": self.presets,
            "rules": self.rules,
        }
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

    def set_hold_now(self, hold_now: bool) -> None:
        with self._lock:
            self.hold_now = bool(hold_now)
            if self.hold_now:
                self.enabled = True
            self._save()
        self._refresh_power()

    def set_timer(self, minutes: int) -> None:
        with self._lock:
            try:
                value = int(minutes)
            except (TypeError, ValueError):
                value = 0
            if value <= 0:
                self.timer_ends_at = None
            else:
                self.timer_ends_at = time.time() + min(value, 24 * 60) * 60
                self.enabled = True
            self._save()
        self._refresh_power()

    def set_power_mode(self, mode: str) -> None:
        with self._lock:
            self.power_mode = mode if mode in POWER_MODES else "both"
            self._save()
        self._refresh_power()

    def set_battery_cutoff(self, enabled: bool, percent: int | None = None) -> None:
        with self._lock:
            self.battery_cutoff_enabled = bool(enabled)
            if percent is not None:
                try:
                    value = int(percent)
                except (TypeError, ValueError):
                    value = self.battery_cutoff_percent
                self.battery_cutoff_percent = min(90, max(5, value))
            self._save()
        self._refresh_power()

    def set_theme(self, theme: str) -> None:
        with self._lock:
            self.theme = theme if theme in THEMES else "dark"
            self._save()

    def set_auto_update(self, enabled: bool) -> None:
        with self._lock:
            self.auto_update = bool(enabled)
            self._save()

    def set_app_rule(self, path: str, trigger: str) -> None:
        path = canonicalize_watch_path(path)
        key = normalize_path(path)
        trigger = trigger if trigger in TRIGGERS else "running"
        with self._lock:
            self.rules[key] = trigger
            self._save()
        self._refresh_power()

    def save_preset(self, name: str) -> None:
        label = str(name or "").strip()[:40]
        if not label:
            return
        with self._lock:
            paths = list(self.watched)
            existing = next((item for item in self.presets if item["name"].lower() == label.lower()), None)
            if existing:
                existing["paths"] = paths
            else:
                self.presets.append({"id": str(uuid.uuid4()), "name": label, "paths": paths})
            self._save()

    def apply_preset(self, preset_id: str) -> None:
        with self._lock:
            preset = next((item for item in self.presets if item["id"] == preset_id), None)
            if not preset:
                return
            self.watched = list(preset["paths"])
            self.enabled = True
            self._save()
        self._refresh_power()

    def delete_preset(self, preset_id: str) -> None:
        with self._lock:
            self.presets = [item for item in self.presets if item["id"] != preset_id]
            self._save()

    def set_update_status(self, status: dict) -> None:
        with self._lock:
            self._update.update(status)

    def update_status(self) -> dict:
        with self._lock:
            return dict(self._update)

    def toggle_watch(self, path: str) -> None:
        path = canonicalize_watch_path(path)
        key = normalize_path(path)
        with self._lock:
            existing = [normalize_path(item) for item in self.watched]
            if key in existing:
                self.watched = [item for item in self.watched if normalize_path(item) != key]
                self.rules.pop(key, None)
            else:
                self.watched.append(path)
                self.rules.setdefault(key, "running")
                self.enabled = True
            self._save()
        self._refresh_power()

    def add_watch(self, path: str) -> None:
        path = canonicalize_watch_path(path)
        key = normalize_path(path)
        with self._lock:
            if key not in {normalize_path(item) for item in self.watched}:
                self.watched.append(path)
                self.rules.setdefault(key, "running")
                self.enabled = True
                self._save()
        self._refresh_power()

    def remove_watch(self, path: str) -> None:
        path = canonicalize_watch_path(path)
        key = normalize_path(path)
        with self._lock:
            self.watched = [item for item in self.watched if normalize_path(item) != key]
            self.rules.pop(key, None)
            self._save()
        self._refresh_power()

    def _battery_blocked(self, battery: dict) -> bool:
        if not self.battery_cutoff_enabled:
            return False
        if not battery.get("onBattery"):
            return False
        percent = battery.get("percent")
        if percent is None:
            return False
        return int(percent) <= self.battery_cutoff_percent

    def _qualifying_paths(self, watched: list[str], rules: dict[str, str]) -> list[str]:
        open_keys = running_paths(watched)
        front = foreground_path()
        qualifying = []
        for path in watched:
            key = normalize_path(path)
            if key not in open_keys:
                continue
            trigger = rules.get(key, "running")
            if trigger == "focused" and not path_matches_foreground(path, front):
                continue
            qualifying.append(path)
        return qualifying

    def _timer_active(self, ends_at: float | None) -> bool:
        return ends_at is not None and ends_at > time.time()

    def _refresh_power(self) -> None:
        with self._lock:
            if self.timer_ends_at is not None and self.timer_ends_at <= time.time():
                self.timer_ends_at = None
                self._save()
            enabled = self.enabled
            watched = list(self.watched)
            rules = dict(self.rules)
            hold_now = self.hold_now
            timer_active = self._timer_active(self.timer_ends_at)
            power_mode = self.power_mode
            cutoff_enabled = self.battery_cutoff_enabled
            cutoff_percent = self.battery_cutoff_percent

        battery = battery_status()
        blocked = False
        if cutoff_enabled and battery.get("onBattery") and battery.get("percent") is not None:
            blocked = int(battery["percent"]) <= cutoff_percent

        qualifying = self._qualifying_paths(watched, rules) if enabled else []
        holding = enabled and not blocked and (hold_now or timer_active or bool(qualifying))
        self._open_watched = qualifying
        self._holding = holding
        self._power.set_awake(holding, power_mode)

    def _watch_loop(self) -> None:
        while not self._stop.is_set():
            self._refresh_power()
            self._stop.wait(1.0)

    def snapshot(self) -> dict:
        apps = list_windowed_apps()
        with self._lock:
            if self.timer_ends_at is not None and self.timer_ends_at <= time.time():
                self.timer_ends_at = None
                self._save()
            watched = list(self.watched)
            enabled = self.enabled
            hold_now = self.hold_now
            timer_ends_at = self.timer_ends_at
            power_mode = self.power_mode
            battery_cutoff_enabled = self.battery_cutoff_enabled
            battery_cutoff_percent = self.battery_cutoff_percent
            theme = self.theme
            auto_update = self.auto_update
            presets = [dict(item) for item in self.presets]
            rules = dict(self.rules)
            update = dict(self._update)

        watched_keys = {normalize_path(path) for path in watched}
        open_keys = running_paths(watched + [app["path"] for app in apps])
        front = foreground_path()
        battery = battery_status()
        blocked = False
        if battery_cutoff_enabled and battery.get("onBattery") and battery.get("percent") is not None:
            blocked = int(battery["percent"]) <= battery_cutoff_percent
        timer_remaining = 0
        if timer_ends_at is not None:
            timer_remaining = max(0, int(timer_ends_at - time.time()))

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
                    "focused": path_matches_foreground(app["path"], front),
                    "watched": key in watched_keys,
                    "rule": rules.get(key, "running"),
                    "icon": self._icon(app["path"]),
                }
            )

        watching = []
        qualifying_names = []
        for path in watched:
            key = normalize_path(path)
            match = next((app for app in apps if normalize_path(app["path"]) == key), None)
            name = match["name"] if match else friendly_name(path)
            title = match["title"] if match else ""
            open_now = key in open_keys
            focused = path_matches_foreground(path, front)
            rule = rules.get(key, "running")
            active = open_now and (rule != "focused" or focused)
            item = {
                "path": path,
                "name": name,
                "title": title,
                "process": Path(path).name,
                "open": open_now,
                "focused": focused,
                "watched": True,
                "rule": rule,
                "active": active,
                "icon": self._icon(path),
            }
            watching.append(item)
            if active:
                qualifying_names.append(name)
            if key not in seen:
                catalog.append(
                    {
                        "path": path,
                        "name": name,
                        "title": title or "Not running right now",
                        "process": Path(path).name,
                        "open": open_now,
                        "focused": focused,
                        "watched": True,
                        "rule": rule,
                        "icon": self._icon(path),
                    }
                )

        timer_active = timer_remaining > 0
        holding = enabled and not blocked and (hold_now or timer_active or bool(qualifying_names))
        open_names = [item["name"] for item in watching if item["open"]]
        return {
            "version": VERSION,
            "enabled": enabled,
            "holding": holding,
            "holdNow": hold_now,
            "timerRemaining": timer_remaining,
            "timerActive": timer_active,
            "powerMode": power_mode,
            "batteryCutoffEnabled": battery_cutoff_enabled,
            "batteryCutoffPercent": battery_cutoff_percent,
            "battery": battery,
            "batteryBlocked": blocked,
            "theme": theme,
            "autoUpdate": auto_update,
            "presets": presets,
            "watching": watching,
            "apps": catalog,
            "openNames": open_names,
            "activeNames": qualifying_names,
            "update": update,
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

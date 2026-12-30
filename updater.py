"""Check GitHub Releases and install a newer TimeOn build."""

from __future__ import annotations

import json
import os
import platform
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from paths import config_dir
from version import GITHUB_REPO, VERSION

API_URL = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
RELEASES_URL = f"https://github.com/{GITHUB_REPO}/releases/latest"
ALLOWED_PREFIX = f"https://github.com/{GITHUB_REPO}/releases/download/"


def parse_version(value: str) -> tuple[int, ...]:
    text = str(value or "").strip().lstrip("vV")
    parts: list[int] = []
    for chunk in text.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts or (0,))


def is_newer(latest: str, current: str = VERSION) -> bool:
    return parse_version(latest) > parse_version(current)


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _request(url: str, timeout: int = 12) -> bytes:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": f"TimeOn/{VERSION}",
            "Accept": "application/vnd.github+json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout, context=_ssl_context()) as response:
        return response.read()


def asset_name() -> str:
    if sys.platform == "darwin":
        machine = platform.machine().lower()
        return "TimeOn-intel.dmg" if machine in {"x86_64", "i386", "i686"} else "TimeOn.dmg"
    bits = platform.architecture()[0]
    return "TimeOn-x86.exe" if bits == "32bit" else "TimeOn.exe"


def check_for_update() -> dict:
    result = {
        "current": VERSION,
        "latest": VERSION,
        "available": False,
        "url": RELEASES_URL,
        "asset": asset_name(),
        "error": "",
    }
    try:
        payload = json.loads(_request(API_URL).decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        result["error"] = str(exc)
        return result

    latest = str(payload.get("tag_name") or payload.get("name") or VERSION)
    result["latest"] = latest.lstrip("vV")
    result["available"] = is_newer(latest, VERSION)
    assets = payload.get("assets") or []
    wanted = asset_name()
    for asset in assets:
        if asset.get("name") == wanted and asset.get("browser_download_url"):
            result["url"] = asset["browser_download_url"]
            break
    else:
        result["url"] = payload.get("html_url") or RELEASES_URL
    return result


def open_releases_page() -> None:
    import webbrowser

    webbrowser.open(RELEASES_URL)


def download_update(url: str) -> Path:
    if not url.startswith(ALLOWED_PREFIX) and url != RELEASES_URL:
        raise ValueError("Update downloads must come from the TimeOn GitHub releases.")
    folder = config_dir() / "updates"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / asset_name()
    data = _request(url, timeout=60)
    target.write_bytes(data)
    return target


def install_windows_update(downloaded: Path) -> None:
    current = Path(sys.executable).resolve()
    helper = Path(tempfile.gettempdir()) / "timeon-update.cmd"
    helper.write_text(
        "\n".join(
            [
                "@echo off",
                "ping 127.0.0.1 -n 3 > nul",
                f'copy /y "{downloaded}" "{current}" > nul',
                f'start "" "{current}"',
                f'del "{downloaded}"',
                'del "%~f0"',
            ]
        ),
        encoding="utf-8",
    )
    subprocess.Popen(["cmd.exe", "/c", str(helper)], close_fds=True)
    os._exit(0)


def apply_update(url: str) -> dict:
    info = {"ok": False, "message": "", "opened": False}
    if not getattr(sys, "frozen", False):
        open_releases_page()
        info["ok"] = True
        info["opened"] = True
        info["message"] = "Opened the GitHub releases page. Source copies are updated by downloading a new build."
        return info

    try:
        downloaded = download_update(url)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        info["message"] = str(exc)
        return info

    if sys.platform == "win32":
        install_windows_update(downloaded)
        info["ok"] = True
        info["message"] = "Installing the update and restarting TimeOn."
        return info

    import webbrowser

    webbrowser.open(downloaded.as_uri())
    info["ok"] = True
    info["opened"] = True
    info["message"] = "Downloaded the Mac disk image. Open it and drag TimeOn into Applications."
    return info

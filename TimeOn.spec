# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path

block_cipher = None
root = Path(SPECPATH)
icon = str(root / "assets" / ("timeon.icns" if sys.platform == "darwin" else "timeon.ico"))

a = Analysis(
    ["app.py"],
    pathex=[str(root)],
    binaries=[],
    datas=[
        (str(root / "ui"), "ui"),
        (str(root / "assets"), "assets"),
    ],
    hiddenimports=[
        "platform_win",
        "platform_mac",
        "paths",
        "watcher",
        "webview",
        "pystray",
        "PIL",
        "psutil",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="TimeOn",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon,
)

if sys.platform == "darwin":
    app = BUNDLE(
        exe,
        name="TimeOn.app",
        icon=icon,
        bundle_identifier="com.timeon.app",
        info_plist={
            "CFBundleName": "TimeOn",
            "CFBundleDisplayName": "TimeOn",
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )

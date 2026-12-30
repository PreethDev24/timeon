# -*- mode: python ; coding: utf-8 -*-

import sys
from pathlib import Path

from version import VERSION

block_cipher = None
root = Path(SPECPATH)
icon = str(root / "assets" / ("timeon.icns" if sys.platform == "darwin" else "timeon.ico"))

hiddenimports = [
    "paths",
    "watcher",
    "updater",
    "version",
    "webview",
    "pystray",
    "PIL",
    "psutil",
    "certifi",
]
if sys.platform == "win32":
    hiddenimports.append("platform_win")
elif sys.platform == "darwin":
    hiddenimports.extend(
        [
            "platform_mac",
            "AppKit",
            "Foundation",
            "WebKit",
            "Quartz",
            "objc",
            "PyObjCTools",
            "UniformTypeIdentifiers",
            "pystray._darwin",
            "webview.platforms.cocoa",
        ]
    )

a = Analysis(
    ["app.py"],
    pathex=[str(root)],
    binaries=[],
    datas=[
        (str(root / "ui"), "ui"),
        (str(root / "assets"), "assets"),
    ],
    hiddenimports=hiddenimports,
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

if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name="TimeOn",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=icon,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.zipfiles,
        a.datas,
        strip=False,
        upx=False,
        upx_exclude=[],
        name="TimeOn",
    )
    app = BUNDLE(
        coll,
        name="TimeOn.app",
        icon=icon,
        bundle_identifier="com.timeon.app",
        info_plist={
            "CFBundleName": "TimeOn",
            "CFBundleDisplayName": "TimeOn",
            "CFBundleShortVersionString": VERSION,
            "CFBundleVersion": VERSION,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "11.0",
        },
    )
else:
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

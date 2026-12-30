<p align="center">
  <img src="assets/logo.png" alt="TimeOn logo" width="128" height="128" />
</p>

<h1 align="center">TimeOn</h1>

<p align="center">
  Keep your screen awake while the apps you care about are open.
</p>

<p align="center">
  <a href="https://github.com/PreethDev24/timeon/releases/latest">Download</a>
  ·
  <a href="https://github.com/PreethDev24/timeon/blob/main/LICENSE">MIT License</a>
  ·
  Windows and macOS
</p>

TimeOn is a desktop app for Windows and Mac. Pick one or more programs, and TimeOn blocks display timeout for as long as any of those programs is running. When they close, your normal sleep and screen-timeout settings take over again.

It is useful for videos, games, dashboards, downloads, presentations, long installs, and anything else that should not go dark just because you stepped away from the mouse.

## Download

Get the latest builds from [GitHub Releases](https://github.com/PreethDev24/timeon/releases/latest):

- **Windows 64-bit:** download [TimeOn.exe](https://github.com/PreethDev24/timeon/releases/latest/download/TimeOn.exe) and open it
- **Windows 32-bit:** download [TimeOn-x86.exe](https://github.com/PreethDev24/timeon/releases/latest/download/TimeOn-x86.exe) and open it
- **Mac with Apple Silicon:** download [TimeOn.dmg](https://github.com/PreethDev24/timeon/releases/latest/download/TimeOn.dmg), open it, and drag TimeOn into Applications
- **Mac with an Intel chip:** download [TimeOn-intel.dmg](https://github.com/PreethDev24/timeon/releases/latest/download/TimeOn-intel.dmg), open it, and drag TimeOn into Applications

No Python install is required for the packaged apps.

## Features

- Lists the apps that currently have windows open
- Lets you watch one app or several at once
- Holds the display awake only while a watched app is running
- Remembers your selected apps between launches
- Can pause holds without forgetting the watch list
- Lives in the system tray or menu bar if you close the window while watching
- Lets you browse for an app that is not open yet
- Runs locally. No account, no telemetry, no cloud service

## How to use it

1. Open TimeOn.
2. Click an app in **Running apps**, such as Chrome, a game, or a video player.
3. The lamp turns on while that app is open, and the screen stays awake.
4. Close the watched app when you are done. TimeOn releases the hold automatically.

Other controls:

- **Search** filters the running-app list.
- **Browse for an app on disk** adds a program that is not open yet. TimeOn starts holding as soon as that program launches.
- **Pause holds** keeps your watch list but temporarily allows normal timeout.
- Closing the window while apps are being watched hides TimeOn to the tray or menu bar. Use the TimeOn icon to open it again or quit.

Saved watch lists:

- Windows: `%APPDATA%\TimeOn\state.json`
- Mac: `~/Library/Application Support/TimeOn/state.json`

## Run from source

If you want to run the Python source instead of a packaged build:

1. Install [Python 3.10 or newer](https://www.python.org/downloads/).
2. Install dependencies:

```bash
python -m pip install -r requirements.txt
```

3. Start the app:

```bash
python app.py
```

Windows source builds also need the Microsoft Edge WebView2 Runtime, which is already included on most Windows 10/11 PCs.

## How it works

TimeOn watches the programs you selected. If watching is enabled and at least one of those programs is running, it asks the operating system to keep the display awake.

- Windows uses `SetThreadExecutionState`
- Mac uses the built-in `caffeinate` tool

When none of the watched apps are running, or holds are paused, TimeOn releases that request. It does not change your system power plan.

## Build the apps yourself

Windows:

```powershell
./scripts/build_windows.ps1
```

A 64-bit Python build writes `dist/release/TimeOn.exe`. A 32-bit Python build can be packaged as `TimeOn-x86.exe`:

```powershell
./scripts/build_windows.ps1 -ReleaseName TimeOn-x86.exe -Constraints constraints-win32.txt
```

Mac:

```bash
bash scripts/build_macos.sh
```

Apple Silicon builds write `dist/release/TimeOn.dmg`. Intel Mac builds write `dist/release/TimeOn-intel.dmg`.

## Troubleshooting

**Windows says the app is unrecognized**
: Packaged builds may show a SmartScreen prompt until the file builds a reputation. Choose **More info** and then **Run anyway** if you downloaded TimeOn from this repository.

**Mac says the app cannot be opened**
: Right-click TimeOn and choose **Open**, or allow it in **System Settings → Privacy & Security**. If the app still will not launch, confirm you downloaded the Apple Silicon or Intel disk image that matches this Mac.

**The screen still times out**
: Confirm the watched app is actually running. Some launchers close after they start a game; watch the game itself instead.

**An app is missing from the list**
: TimeOn shows programs with open windows. Use **Browse for an app on disk** for tray-only, menu-bar, or not-yet-started programs.

**The Windows window is blank**
: Install the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/). 32-bit TimeOn needs the 32-bit WebView2 Runtime.

## Privacy

TimeOn does not collect analytics or send data anywhere. The watch list stays on your computer.

## Project layout

```text
TimeOn/
  app.py                 Desktop window and tray
  watcher.py             Shared watch and keep-awake engine
  platform_win.py        Windows app detection and power hold
  platform_mac.py        macOS app detection and power hold
  ui/                    Interface files
  assets/                Logo and app icons
  scripts/               Windows and Mac build scripts
  TimeOn.spec            PyInstaller packaging
```

## License

TimeOn is released under the [MIT License](LICENSE).

The bundled Figtree and Fraunces fonts are licensed under the SIL Open Font License. See [NOTICE](NOTICE).

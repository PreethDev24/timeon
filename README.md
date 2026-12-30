<p align="center">
  <img src="assets/logo.png" alt="TimeOn logo" width="128" height="128" />
</p>

<h1 align="center">TimeOn</h1>

<p align="center">
  Keep your Windows screen awake while the apps you care about are open.
</p>

<p align="center">
  <a href="https://github.com/PreethDev24/timeon/blob/main/LICENSE">MIT License</a>
  ·
  Windows 10/11
  ·
  Python 3.10+
</p>

TimeOn is a small desktop app for Windows. Pick one or more programs, and TimeOn blocks display timeout for as long as any of those programs is running. When they close, your normal sleep and screen-timeout settings take over again.

It is useful for videos, games, dashboards, downloads, presentations, long installs, and anything else that should not go dark just because you stepped away from the mouse.

## Features

- Lists the apps that currently have windows open
- Lets you watch one app or several at once
- Holds the display awake only while a watched app is running
- Remembers your selected apps between launches
- Can pause holds without forgetting the watch list
- Lives in the system tray if you close the window while watching
- Lets you browse for an `.exe` that is not open yet
- Runs locally. No account, no telemetry, no cloud service

## Requirements

- Windows 10 or Windows 11
- [Python 3.10 or newer](https://www.python.org/downloads/)
- Microsoft Edge WebView2 Runtime, which is already included on most Windows 10/11 PCs

During Python setup, enable **Add python.exe to PATH**.

## Install

1. Download or clone this repository.
2. Double-click `install.bat`.

Or install the dependencies yourself:

```bat
python -m pip install -r requirements.txt
```

## Run

Double-click `Start TimeOn.bat`.

You can also launch it from a terminal in the project folder:

```bat
python app.py
```

## How to use it

1. Open TimeOn.
2. Click an app in **Running apps**, such as Chrome, a game, or a video player.
3. The lamp turns on while that app is open, and the screen stays awake.
4. Close the watched app when you are done. TimeOn releases the hold automatically.

Other controls:

- **Search** filters the running-app list.
- **Browse for an app on disk** adds a program that is not open yet. TimeOn starts holding as soon as that program launches.
- **Pause holds** keeps your watch list but temporarily allows normal timeout.
- Closing the window while apps are being watched hides TimeOn to the tray. Use the tray icon to open it again or quit.

Selected apps are saved in `%APPDATA%\TimeOn\state.json`.

## How it works

TimeOn watches Windows processes for the executables you selected. If watching is enabled and at least one of those processes is running, it asks Windows to keep the display and system awake with `SetThreadExecutionState`. When none of the watched apps are running, or holds are paused, TimeOn releases that request.

This does not change your Windows power plan. It only holds the screen while the chosen apps are open.

## Troubleshooting

**TimeOn does not start**
: Run `install.bat` again and confirm `python --version` works in a new terminal.

**The window is blank**
: Install the [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).

**The screen still times out**
: Confirm the watched app is actually running, not just recently used. Some launchers close after they start a game; watch the game executable instead.

**An app is missing from the list**
: TimeOn shows programs with open windows. Use **Browse for an app on disk** for tray-only or not-yet-started programs.

## Privacy

TimeOn does not collect analytics or send data anywhere. The watch list stays on your PC.

## Project layout

```text
TimeOn/
  app.py              Desktop window and tray
  watcher.py          App detection and keep-awake logic
  ui/                 Interface files
  assets/             Logo and Windows icon
  install.bat         Install Python dependencies
  Start TimeOn.bat    Launch the app
```

## License

TimeOn is released under the [MIT License](LICENSE).

The bundled Figtree and Fraunces fonts are licensed under the SIL Open Font License. See [NOTICE](NOTICE).

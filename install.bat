@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Install Python 3.10 or newer from https://www.python.org/downloads/
  echo Make sure "Add python.exe to PATH" is checked during setup.
  pause
  exit /b 1
)

echo Installing TimeOn dependencies...
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
  echo.
  echo Install failed. Check the messages above and try again.
  pause
  exit /b 1
)

echo.
echo TimeOn is ready. Double-click "Start TimeOn.bat" to launch it.
pause

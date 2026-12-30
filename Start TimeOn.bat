@echo off
setlocal
cd /d "%~dp0"

where pythonw >nul 2>nul
if errorlevel 1 (
  echo Python was not found. Run install.bat first, or install Python 3.10+ from https://www.python.org/downloads/
  pause
  exit /b 1
)

start "" pythonw "%~dp0app.py"

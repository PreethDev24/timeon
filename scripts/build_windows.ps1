$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

python -m pip install -r requirements.txt
python -m PyInstaller --noconfirm --clean TimeOn.spec

New-Item -ItemType Directory -Force -Path "dist\release" | Out-Null
Copy-Item "dist\TimeOn.exe" "dist\release\TimeOn.exe" -Force
Write-Host "Built dist\release\TimeOn.exe"

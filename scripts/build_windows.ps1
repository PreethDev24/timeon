$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

python -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

python -m PyInstaller --noconfirm --clean TimeOn.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

New-Item -ItemType Directory -Force -Path "dist\release" | Out-Null
Copy-Item "dist\TimeOn.exe" "dist\release\TimeOn.exe" -Force
Write-Host "Built dist\release\TimeOn.exe"

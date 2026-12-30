param(
    [string]$PythonExe = "python",
    [string]$ReleaseName = "TimeOn.exe",
    [string]$Constraints = ""
)

$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

if ($Constraints) {
    & $PythonExe -m pip install -r requirements.txt -c $Constraints
} else {
    & $PythonExe -m pip install -r requirements.txt
}
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }

& $PythonExe -m PyInstaller --noconfirm --clean TimeOn.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

New-Item -ItemType Directory -Force -Path "dist\release" | Out-Null
Copy-Item "dist\TimeOn.exe" "dist\release\$ReleaseName" -Force
Write-Host "Built dist\release\$ReleaseName"

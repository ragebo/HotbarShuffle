# Builds dist\HotbarShuffle.exe (one file, no console window).
# Run: powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path ".venv")) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv } else { python -m venv .venv }
}

$venvPython = ".\.venv\Scripts\python.exe"
& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r requirements-dev.txt

& $venvPython -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests failed. The build stopped." }

& $venvPython -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name HotbarShuffle `
    --icon assets\icon.ico `
    --hidden-import pynput.keyboard._win32 `
    --hidden-import pynput.mouse._win32 `
    --exclude-module tkinter `
    run.py
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

Write-Host ""
Write-Host "Done: dist\HotbarShuffle.exe"

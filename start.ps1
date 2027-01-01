$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
if (Test-Path .venv/Scripts/python.exe) {
    $python = '.venv/Scripts/python.exe'
} else {
    $python = 'python'
    if (Test-Path .localdeps) { $env:PYTHONPATH = "$PSScriptRoot\.localdeps;$env:PYTHONPATH" }
}
& $python bot.py

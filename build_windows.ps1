param(
    [switch]$Clean
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

if ($Clean) {
    if (Test-Path ".\build") { Remove-Item ".\build" -Recurse -Force }
    if (Test-Path ".\dist") { Remove-Item ".\dist" -Recurse -Force }
}

python -m pip install -e ".[dev,build]"
python -m PyInstaller --noconfirm --clean semiconductor-analyzer.spec

Write-Host "Build output: dist\SemiconductorAnalyzer\SemiconductorAnalyzer.exe"

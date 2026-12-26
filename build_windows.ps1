# Run from a checkout with a dedicated Python venv and PyInstaller installed.
param([string]$Python, [string]$DistPath='dist')
$ErrorActionPreference = 'Stop'
$savedPath = $env:Path
Push-Location -LiteralPath $PSScriptRoot
try {
    if (-not $Python) {
        $Python = "$PSScriptRoot\build\desktop-venv\Scripts\python.exe"
        if (-not (Test-Path -LiteralPath $Python)) { $Python = "$PSScriptRoot\.venv\Scripts\python.exe" }
    }
    & $Python -B -c "import PyInstaller, numpy, PIL.Image, PIL.ImageFont, PySide6.QtWidgets"
    if ($LASTEXITCODE) { throw 'Check the Windows build dependencies in README.md.' }
    & "$PSScriptRoot\liveboard\build_ocr.ps1"
    & $Python -B -c "from liveboard.panels import logo; from PySide6.QtWidgets import QApplication; app=QApplication(['icon','-platform','offscreen']); assert logo(256).save('build/board.ico')"
    if ($LASTEXITCODE) { throw 'Application icon build failed.' }
    # Prevent unrelated applications (notably Conda) from supplying Qt's ICU
    # or Python's OpenSSL DLLs during dependency discovery.
    $Python = (Get-Command $Python -CommandType Application).Source
    $base = & $Python -c "import sys; print(sys.base_prefix)"
    $env:Path = "$env:WINDIR\System32;$env:WINDIR;$base;$base\DLLs;$(Split-Path $Python)"
    & $Python -B -m PyInstaller --noconfirm --distpath $DistPath seer.spec
    if ($LASTEXITCODE) { throw 'PyInstaller build failed.' }
} finally {
    $env:Path = $savedPath
    Pop-Location
}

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
    & $Python -B -m tools.check_public release
    if ($LASTEXITCODE) { throw 'Check the public index and local changes before building.' }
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
    $stage = Join-Path $PSScriptRoot 'build\release'
    # Keep this script readable under both Windows PowerShell 5 and PowerShell 7.
    $exeName = ([regex]::Match((Get-Content -LiteralPath 'seer.spec' -Raw -Encoding UTF8), "name='([^']+)'")).Groups[1].Value
    if (-not $exeName -or $exeName -ne [IO.Path]::GetFileName($exeName)) { throw 'Invalid EXE name in seer.spec.' }
    $candidate = Join-Path $stage ($exeName + '.exe')
    $destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($DistPath)
    $target = Join-Path $destination (Split-Path -Leaf $candidate)
    if ($candidate -eq $target) { throw 'The build staging directory is reserved.' }
    try {
        & $Python -B -m PyInstaller --noconfirm --distpath $stage seer.spec
        if ($LASTEXITCODE) { throw 'PyInstaller build failed.' }

        $env:Path = $savedPath
        & $Python -B -m tools.check_bundle $candidate
        if ($LASTEXITCODE) { throw 'Package content check failed. Previous release preserved.' }

        # Run the tests against the candidate before replacing the existing release.
        $verify = @'
import os, subprocess, sys
sys.frozen = True
import start
exe = sys.argv[1]
env = dict(os.environ, QT_QPA_PLATFORM='offscreen', PYINSTALLER_RESET_ENVIRONMENT='1')
subprocess.run([exe, '--tool', '-m', 'unittest', '-v', *start.TESTS],
               cwd=os.path.dirname(exe), env=env, check=True)
'@
        & $Python -B -c $verify $candidate
        if ($LASTEXITCODE) { throw 'Bundled tests failed. Previous release preserved.' }

        # A custom DistPath may be on another drive. Rename within the destination.
        [IO.Directory]::CreateDirectory($destination) | Out-Null
        $ready = Join-Path $destination ([IO.Path]::GetRandomFileName())
        [IO.File]::Copy($candidate, $ready)
        try {
            if ([IO.File]::Exists($target)) {
                [IO.File]::Replace($ready, $target, [System.Management.Automation.Language.NullString]::Value)
            } else {
                [IO.File]::Move($ready, $target)
            }
        } finally {
            [IO.File]::Delete($ready)
        }
        Write-Host "Published $target"
    } finally {
        [IO.File]::Delete($candidate)
    }
} finally {
    $env:Path = $savedPath
    Pop-Location
}

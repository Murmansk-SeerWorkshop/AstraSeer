# Run in the selected checkout, even when Python comes from the main checkout.
param(
    [ValidateSet('auto','engine','pets','liveboard','all')]
    [string]$Scope = 'auto',
    [string]$Python
)
$ErrorActionPreference = 'Stop'
Push-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
try {
    $branch = git branch --show-current
    if ($LASTEXITCODE) { throw 'Cannot read the current Git branch.' }
    if ($Scope -eq 'auto') {
        $Scope = switch ($branch) {
            'main' { 'all' }
            'codex/engine' { 'engine' }
            'codex/pets' { 'pets' }
            'codex/liveboard' { 'liveboard' }
        }
        if (-not $Scope) { throw 'Unknown branch. Check the worktree and specify -Scope explicitly.' }
    }
    if (-not $Python) {
        $common = git rev-parse --path-format=absolute --git-common-dir
        if ($LASTEXITCODE) { throw 'Cannot locate the main checkout.' }
        $main = Split-Path -Parent $common
        $Python = @(
            '.\build\desktop-venv\Scripts\python.exe'
            '.\.venv\Scripts\python.exe'
            (Join-Path $main 'build\desktop-venv\Scripts\python.exe')
            (Join-Path $main '.venv\Scripts\python.exe')
        ) | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
        if (-not $Python) { $Python = (Get-Command python -CommandType Application).Source }
    }
    Write-Host "Root=$PWD Branch=$branch Scope=$Scope Python=$Python"
    $desktop = $Scope -in 'liveboard','all'
    if ($desktop) {
        & $Python -X utf8 -B -c "import numpy, PIL.ImageFont, PySide6.QtWidgets"
        if ($LASTEXITCODE) { throw 'Windows desktop dependencies missing.' }
        & .\liveboard\build_ocr.ps1
        if (-not (Test-Path -LiteralPath '.\build\ocr\WindowsOCR.exe' -PathType Leaf)) {
            throw 'The OCR helper is missing in this worktree.'
        }
    }
    [string[]]$targets = switch ($Scope) {
        'all' { 'discover' }
        'engine' { 'test_pvp','test_pvp_*','test_trial','test_trial_effects','test_trial_session' }
        'pets' { 'test_pvp','test_pvp_*','test_trial','test_trial_effects','test_trial_session','test_roster' }
        'liveboard' { 'test_liveboard','test_session','test_health','test_fastocr','test_desktop','test_dock','test_windows','test_trial_desktop' }
    }
    if ($Scope -ne 'all') {
        $targets = foreach ($pattern in $targets) {
            $files = Get-ChildItem -File -Filter "$pattern.py"
            if (-not $files) { throw "Missing module tests: $pattern.py" }
            $files.BaseName
        }
    }
    & $Python -X utf8 -B -m unittest @targets -q
    if ($LASTEXITCODE) { throw 'Python tests failed.' }
    if ($desktop) {
        & node --test liveboard/test_model.cjs
        if ($LASTEXITCODE) { throw 'Web tests failed.' }
    }
} finally {
    Pop-Location
}

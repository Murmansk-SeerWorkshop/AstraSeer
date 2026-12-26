# Build with the .NET Framework compiler and Windows metadata shipped with Windows.
$ErrorActionPreference = 'Stop'
$framework = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319'
$metadata = Join-Path $env:WINDIR 'System32\WinMetadata'
$out = Join-Path (Split-Path $PSScriptRoot) 'build\ocr'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$references = foreach ($name in 'Foundation', 'Globalization', 'Graphics', 'Media', 'Storage') {
    "/reference:$metadata\Windows.$name.winmd"
}
& "$framework\csc.exe" /nologo /optimize+ /platform:x64 "/out:$out\WindowsOCR.exe" `
    /reference:System.Runtime.dll /reference:System.Runtime.WindowsRuntime.dll `
    /reference:System.Web.Extensions.dll @references "$PSScriptRoot\WindowsOCR.cs"
if ($LASTEXITCODE) { throw 'Windows OCR build failed.' }

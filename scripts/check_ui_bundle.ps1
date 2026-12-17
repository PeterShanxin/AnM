param([string]$BundleDir = "dist/AnM")

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$source = Join-Path $PSScriptRoot "../src/anm/gui_web/assets"
$assets = Join-Path $BundleDir "_internal/anm/gui_web/assets"
if (-not (Test-Path -LiteralPath (Join-Path $assets "index.html") -PathType Leaf)) {
    throw "Missing UI entry point in $assets"
}

foreach ($file in Get-ChildItem -LiteralPath $source -File -Recurse) {
    $relative = [IO.Path]::GetRelativePath($source, $file.FullName)
    $copy = Join-Path $assets $relative
    if ((Get-FileHash -LiteralPath $copy).Hash -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {
        throw "Bundled UI file differs from source: $relative"
    }
}
Write-Host "Verified the bundled UI in $assets"

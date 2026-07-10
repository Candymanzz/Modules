param(
    [string]$BackendDir = (Join-Path $PSScriptRoot "..\backend")
)

$ErrorActionPreference = "Stop"

$nativeDir = Join-Path $PSScriptRoot "..\native\win64"
$venvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

if (-not (Test-Path $venvPython)) {
    Write-Error "Virtualenv not found: $venvPython`nCreate it first: python -m venv .venv && pip install -r requirements.txt"
}

$pyzbarDir = & $venvPython -c "import pyzbar, pathlib; print(pathlib.Path(pyzbar.__file__).parent)"
if (-not $pyzbarDir) {
    Write-Error "pyzbar is not installed in the venv"
}

$files = @("libzbar-64.dll", "libiconv.dll")
foreach ($name in $files) {
    $source = Join-Path $nativeDir $name
    if (-not (Test-Path $source)) {
        Write-Error "Missing vendored file: $source"
    }
    $dest = Join-Path $pyzbarDir $name
    Copy-Item -Force $source $dest
    Write-Host "Copied $name -> $dest"
}

& $venvPython -c "from pyzbar.pyzbar import decode; print('pyzbar OK')"
Write-Host "Native libraries installed."

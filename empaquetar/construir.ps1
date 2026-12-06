# Arma dist\yt-descargas-instalador-<version>.exe
#   1. Ícono (assets\icono.ico)  2. Ejecutable con flet pack (PyInstaller, una carpeta)
#   3. Copia ffmpeg/ffprobe adentro  4. Instalador con Inno Setup
# Uso: powershell -ExecutionPolicy Bypass -File empaquetar\construir.ps1
$ErrorActionPreference = "Stop"
$raiz = Split-Path -Parent $PSScriptRoot
Set-Location $raiz
$version = (Get-Content VERSION -Raw).Trim()
Write-Host "== yt-descargas $version =="

python -m pip install -q -r requirements.txt pyinstaller
python empaquetar\hacer_icono.py

if (Test-Path dist\yt-descargas) { Remove-Item -Recurse -Force dist\yt-descargas }
$partes = $version.Split(".")
flet pack main.py -y -D --name yt-descargas --icon assets\icono.ico `
    --add-data "assets:assets" `
    --product-name "yt-descargas" --file-description "yt-descargas" `
    --product-version $version --file-version "$($partes[0]).$($partes[1]).$($partes[2]).0" `
    --copyright "Nahuel Corsi"
if ($LASTEXITCODE -ne 0) { throw "flet pack falló" }

# ffmpeg: el de esta PC (winget Gyan.FFmpeg) o el que diga $env:FFMPEG_DIR
$ffdir = $env:FFMPEG_DIR
if (-not $ffdir) { $ffdir = Split-Path -Parent (Get-Command ffmpeg).Source }
New-Item -ItemType Directory -Force dist\yt-descargas\ffmpeg | Out-Null
foreach ($exe in "ffmpeg.exe", "ffprobe.exe") { Copy-Item (Join-Path $ffdir $exe) dist\yt-descargas\ffmpeg\ }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
          "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
          "$env:ProgramFiles\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "No encuentro Inno Setup 6 (winget install JRSoftware.InnoSetup)" }
& $iscc "/DVersion=$version" empaquetar\instalador.iss
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falló" }
Write-Host "Listo: dist\yt-descargas-instalador-$version.exe"

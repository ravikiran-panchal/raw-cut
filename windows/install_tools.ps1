# raw-cut: install the tools into windows\tools (Windows 10/11, 64-bit). Not needed with the Releases zip.
# Downloads: standalone Python 3.12 (+ numpy, Pillow), ffmpeg (gyan.dev essentials), whisper.cpp
# (whisper-bin-x64), the Whisper small model (~490 MB).
# Run:  powershell -ExecutionPolicy Bypass -File windows\install_tools.ps1
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $Here
$T = Join-Path $Here "tools"
$Bin = Join-Path $T "bin"
$Models = Join-Path $Root "models"
New-Item -ItemType Directory -Force -Path $Bin, $Models | Out-Null
$PyTag = "20261201"; $PyVer = "3.12.16"; $WhisperTag = "b5907"

$Py = Join-Path $T "python\python.exe"
if (-not (Test-Path $Py)) {
  Write-Host "Python $PyVer ..."
  $tgz = Join-Path $T "py.tar.gz"
  Invoke-WebRequest "https://github.com/astral-sh/python-build-standalone/releases/download/$PyTag/cpython-$PyVer+$PyTag-x86_64-pc-windows-msvc-install_only.tar.gz" -OutFile $tgz
  tar -xzf $tgz -C $T; Remove-Item $tgz
}
& $Py -m pip install --quiet --upgrade numpy pillow

if (-not (Test-Path (Join-Path $Bin "ffmpeg.exe"))) {
  Write-Host "ffmpeg ..."
  $zip = Join-Path $T "ffmpeg.zip"
  Invoke-WebRequest "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip" -OutFile $zip
  $x = Join-Path $T "ffx"; Expand-Archive $zip -DestinationPath $x -Force
  Get-ChildItem $x -Recurse -Include ffmpeg.exe, ffprobe.exe | Copy-Item -Destination $Bin -Force
  Get-ChildItem $x -Recurse -Filter LICENSE* | Select-Object -First 1 | Copy-Item -Destination (Join-Path $T "FFMPEG_LICENSE.txt") -Force
  Remove-Item $zip; Remove-Item $x -Recurse -Force
}

if (-not (Test-Path (Join-Path $Bin "whisper-cli.exe"))) {
  Write-Host "whisper.cpp ..."
  $zip = Join-Path $T "whisper.zip"
  Invoke-WebRequest "https://github.com/ggml-org/whisper.cpp/releases/download/$WhisperTag/whisper-bin-x64.zip" -OutFile $zip
  $x = Join-Path $T "wx"; Expand-Archive $zip -DestinationPath $x -Force
  Get-ChildItem $x -Recurse -Include *.exe, *.dll | Copy-Item -Destination $Bin -Force
  Remove-Item $zip; Remove-Item $x -Recurse -Force
}

if (-not (Get-ChildItem $Models -Filter "ggml-*.bin" -ErrorAction SilentlyContinue)) {
  Write-Host "Whisper small model (~490 MB) ..."
  Invoke-WebRequest "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-small.bin" -OutFile (Join-Path $Models "ggml-small.bin")
}

& $Py -I (Join-Path $Root "engine\rawcut.py") doctor

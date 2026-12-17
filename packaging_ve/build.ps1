$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

python -m PyInstaller --noconfirm --onefile --windowed `
    --name VideoEditor `
    --collect-all faster_whisper `
    --collect-all ctranslate2 `
    --copy-metadata faster-whisper `
    --exclude-module torch `
    --exclude-module torchaudio `
    --exclude-module torchvision `
    --exclude-module matplotlib `
    --exclude-module pandas `
    --exclude-module IPython `
    --exclude-module pytest `
    editor_gui.py

if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

$exe = Get-Item (Join-Path $root 'dist\VideoEditor.exe')
Write-Output ("Built: {0} ({1:N0} bytes)" -f $exe.FullName, $exe.Length)

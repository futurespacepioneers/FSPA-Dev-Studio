$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

python -m pip install --upgrade pip pyinstaller
python -m pip install -r requirements.txt
pyinstaller --clean --noconfirm build/fspa_dev_studio.spec

Write-Host "Built Windows application at: dist\FSPADevStudio\FSPADevStudio.exe"

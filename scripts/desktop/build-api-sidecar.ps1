$ErrorActionPreference = 'Stop'
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
$ApiRoot = Join-Path $RepoRoot 'apps/api'
$Destination = Join-Path $RepoRoot 'apps/desktop/resources/api'
$Python = Join-Path $ApiRoot '.venv/Scripts/python.exe'
& $Python -m pip install 'pyinstaller>=6.14,<7'
if (Test-Path $Destination) { Remove-Item -Recurse -Force $Destination }
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
& $Python -m PyInstaller `
  --noconfirm `
  --clean `
  --onedir `
  --name ugc-foundry-api `
  --paths (Join-Path $ApiRoot 'src') `
  --distpath $Destination `
  --workpath (Join-Path $RepoRoot 'data/temp/pyinstaller') `
  --specpath (Join-Path $RepoRoot 'data/temp') `
  --collect-all keyring `
  --collect-all piper `
  --collect-submodules uvicorn `
  --collect-submodules sqlalchemy `
  --collect-submodules pydantic `
  --collect-submodules pydantic_settings `
  --collect-submodules fastapi `
  (Join-Path $ApiRoot 'src/ugc_foundry/desktop_main.py')
Write-Host "API sidecar ready at $Destination/ugc-foundry-api"

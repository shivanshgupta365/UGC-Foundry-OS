$ErrorActionPreference = "Stop"
Copy-Item .env.example .env -ErrorAction SilentlyContinue
pnpm install
python -m venv apps/api/.venv
apps/api/.venv/Scripts/python.exe -m pip install -e "apps/api[dev,local-media]"
Push-Location apps/api
try {
  .venv/Scripts/alembic.exe upgrade head
  .venv/Scripts/python.exe -m ugc_foundry.seed
} finally {
  Pop-Location
}
& scripts/setup/install-comfyui.ps1
Write-Host "UGC Foundry OS is ready. Run pnpm desktop:dev."

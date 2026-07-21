$ErrorActionPreference = "Stop"
Copy-Item .env.example .env -ErrorAction SilentlyContinue
pnpm install
python -m venv apps/api/.venv
apps/api/.venv/Scripts/python.exe -m pip install -e "apps/api[dev,local-media]"
docker compose up -d postgres redis
apps/api/.venv/Scripts/alembic.exe -c apps/api/alembic.ini upgrade head
apps/api/.venv/Scripts/python.exe -m ugc_foundry.seed
Write-Host "UGC Foundry OS is ready. Run scripts/setup/dev.ps1."

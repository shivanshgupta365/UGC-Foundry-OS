$ErrorActionPreference = "Stop"
docker compose up -d postgres redis
pnpm dev

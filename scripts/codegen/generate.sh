#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
api_python="$repo_root/apps/api/.venv/bin/python"
if [ ! -x "$api_python" ]; then
  echo "API virtual environment is missing. Run make setup first." >&2
  exit 1
fi
(
  cd "$repo_root/apps/api"
  "$api_python" -c 'import json; from ugc_foundry.main import app; print(json.dumps(app.openapi(), indent=2))'
) > "$repo_root/openapi.json"
cd "$repo_root"
pnpm --filter @ugc-foundry/api-client generate

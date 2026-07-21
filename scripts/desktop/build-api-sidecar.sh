#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
api_root="$repo_root/apps/api"
destination="$repo_root/apps/desktop/resources/api"
"$api_root/.venv/bin/python" -m pip install 'pyinstaller>=6.14,<7'
case "$destination" in
  "$repo_root/apps/desktop/resources/api") ;;
  *) echo "Refusing to replace unexpected destination: $destination" >&2; exit 1 ;;
esac
if [ -d "$destination" ]; then
  rm -r "$destination"
fi
mkdir -p "$destination"
"$api_root/.venv/bin/pyinstaller" \
  --noconfirm \
  --clean \
  --onedir \
  --name ugc-foundry-api \
  --paths "$api_root/src" \
  --distpath "$destination" \
  --workpath "$repo_root/data/temp/pyinstaller" \
  --specpath "$repo_root/data/temp" \
  --collect-all keyring \
  --collect-all piper \
  --collect-submodules uvicorn \
  --collect-submodules sqlalchemy \
  --collect-submodules pydantic \
  --collect-submodules pydantic_settings \
  --collect-submodules fastapi \
  "$api_root/src/ugc_foundry/desktop_main.py"
echo "API sidecar ready at $destination/ugc-foundry-api"

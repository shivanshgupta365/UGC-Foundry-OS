#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
stamp=$(date -u +%Y%m%dT%H%M%SZ)
destination="$repo_root/data/backups/$stamp"
if [ -n "${UGC_FOUNDRY_SQLITE_PATH:-}" ]; then
  sqlite_path=$UGC_FOUNDRY_SQLITE_PATH
elif [ "$(uname -s)" = "Darwin" ] && [ -f "$HOME/Library/Application Support/UGC Foundry OS/ugc-foundry.db" ]; then
  sqlite_path="$HOME/Library/Application Support/UGC Foundry OS/ugc-foundry.db"
else
  sqlite_path="$repo_root/data/ugc_foundry.db"
fi
mkdir -p "$destination"

if [ -f "$sqlite_path" ]; then
  if command -v sqlite3 >/dev/null 2>&1; then
    sqlite3 "$sqlite_path" ".backup '$destination/database.sqlite'"
  else
    cp "$sqlite_path" "$destination/database.sqlite"
  fi
else
  echo "No database is available to back up" >&2
  exit 1
fi

tar -C "$repo_root/data" -czf "$destination/assets.tar.gz" assets renders exports 2>/dev/null || true
printf '{"version":1,"created_at":"%s","database":"database.sqlite","assets":"assets.tar.gz"}\n' "$stamp" > "$destination/manifest.json"
(cd "$destination" && find . -type f -maxdepth 1 ! -name SHA256SUMS -exec shasum -a 256 {} \;) > "$destination/SHA256SUMS"
echo "$destination"

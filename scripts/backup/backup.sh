#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
stamp=$(date -u +%Y%m%dT%H%M%SZ)
destination="$repo_root/data/backups/$stamp"
sqlite_path=${UGC_FOUNDRY_SQLITE_PATH:-"$repo_root/data/ugc_foundry.db"}
mkdir -p "$destination"

if command -v pg_dump >/dev/null 2>&1 && docker compose -f "$repo_root/docker-compose.yml" ps postgres --status running >/dev/null 2>&1; then
  docker compose -f "$repo_root/docker-compose.yml" exec -T postgres pg_dump -U ugc_foundry -Fc ugc_foundry > "$destination/database.dump"
elif [ -f "$sqlite_path" ]; then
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
printf '{"version":1,"created_at":"%s","database":"%s","assets":"assets.tar.gz"}\n' "$stamp" "$(find "$destination" -maxdepth 1 -name 'database.*' -exec basename {} \;)" > "$destination/manifest.json"
(cd "$destination" && find . -type f -maxdepth 1 ! -name SHA256SUMS -exec shasum -a 256 {} \;) > "$destination/SHA256SUMS"
echo "$destination"

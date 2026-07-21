#!/bin/sh
set -eu

if [ "$#" -ne 1 ]; then
  echo "Usage: $0 /absolute/path/to/backup" >&2
  exit 2
fi
source_dir=$(CDPATH= cd -- "$1" && pwd)
repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
sqlite_target=${UGC_FOUNDRY_SQLITE_PATH:-"$repo_root/data/ugc_foundry.db"}
test -f "$source_dir/manifest.json"
(cd "$source_dir" && shasum -a 256 -c SHA256SUMS)

if [ -f "$source_dir/database.dump" ]; then
  docker compose -f "$repo_root/docker-compose.yml" exec -T postgres dropdb -U ugc_foundry --if-exists ugc_foundry
  docker compose -f "$repo_root/docker-compose.yml" exec -T postgres createdb -U ugc_foundry ugc_foundry
  docker compose -f "$repo_root/docker-compose.yml" exec -T postgres pg_restore -U ugc_foundry -d ugc_foundry --clean --if-exists < "$source_dir/database.dump"
elif [ -f "$source_dir/database.sqlite" ]; then
  mkdir -p "$(dirname -- "$sqlite_target")"
  restore_temp="$sqlite_target.restore-temp"
  cp "$source_dir/database.sqlite" "$restore_temp"
  mv "$restore_temp" "$sqlite_target"
else
  echo "Backup has no supported database artifact" >&2
  exit 1
fi

if [ -f "$source_dir/assets.tar.gz" ]; then
  if tar -tzf "$source_dir/assets.tar.gz" | awk '/^\// || /(^|\/)\.\.($|\/)/ { bad=1 } END { exit bad ? 0 : 1 }'; then
    echo "Backup contains an unsafe asset path" >&2
    exit 1
  fi
  tar -C "$repo_root/data" -xzf "$source_dir/assets.tar.gz"
fi
echo "Restored $source_dir"

#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
comfy_root="$repo_root/tools/ComfyUI"
test -x "$comfy_root/.venv/bin/python"
cd "$comfy_root"
exec .venv/bin/python main.py --listen 127.0.0.1 --port 8188

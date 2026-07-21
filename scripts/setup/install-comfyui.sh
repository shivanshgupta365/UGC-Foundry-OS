#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
destination="$repo_root/tools/ComfyUI"
if [ ! -d "$destination/.git" ]; then
  git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git "$destination"
fi
python3 -m venv "$destination/.venv"
"$destination/.venv/bin/pip" install --timeout 300 --retries 10 -r "$destination/requirements.txt"
cp "$repo_root/infrastructure/comfyui/extra_model_paths.yaml" "$destination/extra_model_paths.yaml"
echo "ComfyUI installed. Start with scripts/setup/start-comfyui.sh"

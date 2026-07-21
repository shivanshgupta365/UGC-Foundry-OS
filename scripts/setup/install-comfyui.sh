#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
destination="$repo_root/tools/ComfyUI"
if [ ! -d "$destination/.git" ]; then
  git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git "$destination"
fi
python3 -m venv "$destination/.venv"
# The optional template gallery pulls hundreds of MB of preview media. Foundry
# ships its audited API workflow, so install the runtime without that gallery.
sed '/^comfyui-workflow-templates==/d' "$destination/requirements.txt" | "$destination/.venv/bin/pip" install --timeout 300 --retries 10 -r /dev/stdin
cp "$repo_root/infrastructure/comfyui/extra_model_paths.yaml" "$destination/extra_model_paths.yaml"
echo "ComfyUI installed. Start with scripts/setup/start-comfyui.sh"

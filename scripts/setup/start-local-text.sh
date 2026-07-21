#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
model="$repo_root/models/qwen3.5-4b/Qwen3.5-4B-Q4_K_M.gguf"
projector="$repo_root/models/qwen3.5-4b/mmproj-F16.gguf"
test -f "$model"
test -f "$projector"

if command -v llama-server >/dev/null 2>&1; then
  exec llama-server -m "$model" --mmproj "$projector" --alias qwen3.5-4b --host 127.0.0.1 --port 11434 -c 8192 -ngl 999
fi

echo "llama-server is required. macOS: brew install llama.cpp. Windows: install llama.cpp CUDA release and add llama-server to PATH." >&2
exit 1

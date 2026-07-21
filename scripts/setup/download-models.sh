#!/bin/sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/../.." && pwd)
hf_bin=${HF_BIN:-hf}
if ! command -v "$hf_bin" >/dev/null 2>&1; then
  echo "Install the Hugging Face CLI first: curl -LsSf https://hf.co/cli/install.sh | bash" >&2
  exit 1
fi

cd "$repo_root"
mkdir -p models/qwen3.5-4b models/qwen3-embedding-0.6b models/sdxl-turbo models/ltx-video-2b models/faster-whisper-small-en models/piper

"$hf_bin" download unsloth/Qwen3.5-4B-GGUF Qwen3.5-4B-Q4_K_M.gguf mmproj-F16.gguf README.md --local-dir models/qwen3.5-4b
"$hf_bin" download Qwen/Qwen3-Embedding-0.6B-GGUF Qwen3-Embedding-0.6B-Q8_0.gguf README.md --local-dir models/qwen3-embedding-0.6b
"$hf_bin" download stabilityai/sdxl-turbo sd_xl_turbo_1.0_fp16.safetensors LICENSE.md README.md --local-dir models/sdxl-turbo
"$hf_bin" download Lightricks/LTX-Video ltxv-2b-0.9.8-distilled-fp8.safetensors model_index.json README.md --local-dir models/ltx-video-2b
"$hf_bin" download Comfy-Org/mochi_preview_repackaged split_files/text_encoders/t5xxl_fp8_e4m3fn_scaled.safetensors --local-dir models/ltx-video-2b/text-encoder-download
"$hf_bin" download Systran/faster-whisper-small.en --local-dir models/faster-whisper-small-en
"$hf_bin" download rhasspy/piper-voices en/en_US/lessac/medium/en_US-lessac-medium.onnx en/en_US/lessac/medium/en_US-lessac-medium.onnx.json --local-dir models/piper

echo "Local model stack downloaded. Model weights are ignored by Git."

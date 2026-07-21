#!/usr/bin/env sh
set -eu
node --version
pnpm --version
python3 --version
ffmpeg -version | head -n 1
ffprobe -version | head -n 1
python3 scripts/setup/verify-models.py

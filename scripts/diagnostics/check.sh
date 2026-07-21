#!/usr/bin/env sh
set -eu
node --version
pnpm --version
python3 --version
docker --version
docker compose version
ffmpeg -version | head -n 1
ffprobe -version | head -n 1
docker compose ps

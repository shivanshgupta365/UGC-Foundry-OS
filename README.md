# UGC Foundry OS

UGC Foundry OS is a local-first content and go-to-market operating system for taking a product, audience problem, trend, or raw idea through strategy, scripting, storyboarding, media preparation, rendering, review, export, analytics, and learning.

The product is designed for one operator. It runs either as a browser development stack with PostgreSQL/Redis in Docker, or as a packaged Electron desktop application with a private SQLite database and managed native sidecars. Remotion, FFmpeg and local AI runtimes remain native so the host GPU is accessible.

## Desktop application

The verified Apple-silicon installer is [apps/desktop/release/UGC-Foundry-OS-0.1.0-arm64.dmg](apps/desktop/release/UGC-Foundry-OS-0.1.0-arm64.dmg), with hashes in [apps/desktop/release/SHA256SUMS](apps/desktop/release/SHA256SUMS). It starts and stops the API, production Next.js server and local ComfyUI runtime with the app, binds them only to `127.0.0.1`, and stores operator data under the operating-system application-data directory.

Build installers from source on their native operating system:

```bash
pnpm desktop:mac
```

```powershell
pnpm desktop:windows
```

The Windows NSIS build is exercised by `.github/workflows/desktop-release.yml`; a Windows executable must be produced on a Windows runner because the Python API sidecar is platform-native. Local model weights remain external to the installer so a 20 GB model bundle is not duplicated on every app update.

## Quick start

Requirements: Node.js 22+, pnpm 11+, Python 3.11+, Docker, FFmpeg, and ffprobe.

```bash
cp .env.example .env
make setup
make dev
```

Open `http://127.0.0.1:3000`. API documentation is available at `http://127.0.0.1:8000/docs`.

Generation is free and local by default. Download Qwen3.5-4B, Qwen3 Embedding, SDXL Turbo, lightweight LTX-Video 2B, faster-whisper and Piper with `make models`. When a local runtime is offline, credential-free development uses deterministic mock output and labels it clearly. OpenAI and FastRouter are optional paid adapters only.

Codex CLI powers the opt-in Automation Studio: a separate, durable workflow surface for structured strategy, hook, script, storyboard, media, render and metadata quality gates. It uses the operator's existing Codex/ChatGPT sign-in, runs read-only in an isolated folder, records scores and decisions, and never replaces the local model stack or becomes a chat interface.

## Main operator flow

1. Create or select a brand, audience, product, offer, campaign goal, funnel stage, platform, and format.
2. Generate and score ideas, compare hooks, create a script, and build a storyboard.
3. Assign licensed/uploaded or generated assets and narration.
4. Render a preview, review compliance, approve, and render final media.
5. Export a platform package, record results, and generate explainable recommendations.

See [docs/operator-guide.md](docs/operator-guide.md), [docs/architecture.md](docs/architecture.md), [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md), and [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md).

# UGC Foundry OS

UGC Foundry OS is a desktop-only, end-to-end automation system for creating posts, TikToks, Instagram Reels and YouTube Shorts. One operator can manage many brands, turn a product URL into controlled creative variants, generate local media and audio, review quality evidence, approve publishing, import performance and generate the next batch from winners.

## Production architecture

- Electron tray app supervises FastAPI, Next.js, llama.cpp, ComfyUI, the durable worker, scheduler and rendering subprocesses.
- SQLite is the desktop source of truth. Every pipeline stage is checkpointed and recoverable.
- Qwen/llama.cpp, SDXL, LTX-Video, Piper and faster-whisper are the only production generation runtimes.
- FFmpeg and Remotion render real scene assets, narration, animated word captions, music and SFX.
- Platform delivery supports export-only, platform draft and approval-gated direct publishing.
- Tokens live in the OS keychain. Media stays local except for a short-lived one-time HTTPS grant when Instagram must fetch an approved artifact.
- The API binds to a random loopback port and requires a per-launch 256-bit nonce.

Codex is development tooling and is not a production runtime dependency.

## Desktop development

Requirements: Node.js 22+, pnpm 11.9, Python 3.11, FFmpeg/ffprobe and the local model stack.

```bash
cp .env.example .env
make setup
make models
pnpm desktop:dev
```

The Electron tray app starts the private API and web server on random ports. Use its tray menu to open the workspace, pause/resume automation, inspect jobs and resource use, configure launch-at-login or shut down all child processes.

Build native installers on their target operating system:

```bash
pnpm desktop:mac
```

```powershell
pnpm desktop:windows
```

## Core acceptance path

1. Paste a product URL and confirm extracted product facts, media rights and approved/disallowed claims.
2. Create a durable automation recipe with platforms, controlled variant axes, cadence, timezone, runtime budget and approval mode.
3. Generate three distinct scripts/storyboards and assign real generated or uploaded scene media.
4. Review per-scene crop, trim, focal point, duration, captions, narration and transitions.
5. Generate Piper narration, align faster-whisper word timings and mix music/SFX with voice ducking and loudness normalization.
6. Pass concrete pre/post render quality gates, review and approve.
7. Export, send to platform draft or publish through an approved social account.
8. Import normalized analytics and create a deduplicated child batch that mutates one axis from the winner.

## Validation

```bash
pnpm lint
pnpm typecheck
pnpm test
pnpm build
make render-smoke-test
python3 scripts/setup/verify-models.py
```

Model files are downloaded at pinned Hugging Face revisions and verified against [config/model-manifest.json](config/model-manifest.json). Check the included license notes before commercial distribution; SDXL and LTX carry conditions beyond permissive open-source licenses.

See [docs/operator-guide.md](docs/operator-guide.md), [docs/architecture.md](docs/architecture.md), [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md), and [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md).

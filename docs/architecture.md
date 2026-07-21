# Architecture

UGC Foundry OS is a localhost, single-operator system. Its domain model and API are the source of truth; all generation, render, compliance, export and learning actions persist before the interface reports completion.

## Runtime map

- `apps/web`: Next.js/TypeScript operator interface on an Electron-assigned loopback port.
- `apps/api`: FastAPI, Pydantic, SQLAlchemy and Alembic on an Electron-assigned loopback port protected by a per-launch nonce.
- `apps/render-worker`: SQLite-leased durable worker with heartbeats, retries, stage checkpoints and process-tree cancellation. Inline execution is test/development-only.
- `apps/scheduler`: SQLite-backed recipe, publication, analytics and missed-run evaluator. Approval remains the default publishing boundary.
- `packages/video-templates`: eight Remotion video compositions and five Remotion still compositions.
- `apps/desktop`: Electron application supervisor and macOS DMG/ZIP plus Windows NSIS packaging. The renderer has no Node.js access, rejects permissions and opens non-local navigation in the system browser.
- SQLite and local files: sole desktop persistence and media storage. Alembic/SQLAlchemy keep a future database-portability seam without adding a second runtime today.
- FFmpeg/ffprobe, Remotion, llama.cpp, ComfyUI, Piper and faster-whisper: native processes so the host GPU is accessible.

## Generation routing

`LOCAL_ONLY` is the desktop production default. Qwen/llama.cpp, SDXL, LTX-Video, Piper, faster-whisper, FFmpeg and Remotion run on the operator device. Development may use the clearly labelled deterministic mock, but desktop and production builds fail visibly when a required local worker is unavailable; there is no cloud generation fallback.

| Capability | Default local implementation | Contract fallback |
| --- | --- | --- |
| Text, structured output, vision | Qwen3.5-4B Q4_K_M via llama.cpp | Deterministic mock |
| Embeddings | Qwen3-Embedding-0.6B Q8_0 | Deterministic mock |
| Images | SDXL Turbo FP16 | Deterministic mock |
| Video generation | LTX-Video 2B distilled FP8 via ComfyUI | Licensed/uploaded footage or deterministic mock |
| Speech to text | faster-whisper-small.en | Deterministic mock |
| Text to speech | Piper en_US-lessac-medium | Deterministic mock |
| Strategy power-up | Local Qwen workflow | Deterministic mock in development |

Cloud generation is not part of the production runtime. Codex remains repository development tooling only.

## Safety boundaries

- UUID storage keys, SHA-256 duplicate detection, atomic promotion and canonical-path validation protect local media.
- Credentials are held by macOS Keychain or Windows Credential Manager; the database stores opaque references.
- Product intake validates every redirect target, blocks private/local destinations and streams within a strict byte limit before parsing.
- Subprocesses are argument arrays. User text never becomes a shell command.
- Quality and approval checks gate publishing. Platform restrictions degrade direct publishing to draft/export rather than bypassing policy.

## Persistence and recovery

SQLite is the only development and packaged-desktop store. Durable jobs, stage attempts and artifact hashes persist before work is acknowledged; expired leases recover on restart and changed inputs invalidate only downstream stages. Cost, quality and audit records are append-only. Backup packages contain the SQLite database, local media archive, manifest and SHA-256 inventory.

## Desktop lifecycle

Electron enforces one app instance, chooses random loopback-only ports, generates a 256-bit bearer nonce, starts the platform-native PyInstaller API sidecar and standalone Next.js server, then starts llama.cpp, ComfyUI, the durable worker and scheduler. Normal close, cancellation, `SIGINT` and `SIGTERM` stop full managed process trees. FFmpeg and ffprobe ship with the app, while pinned model weights remain in a separately managed local model root.

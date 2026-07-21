# Architecture

UGC Foundry OS is a localhost, single-operator system. Its domain model and API are the source of truth; all generation, render, compliance, export and learning actions persist before the interface reports completion.

## Runtime map

- `apps/web`: Next.js/TypeScript operator interface on `127.0.0.1:3000`.
- `apps/api`: FastAPI, Pydantic, SQLAlchemy and Alembic on `127.0.0.1:8000`.
- `apps/render-worker`: Dramatiq render worker. Inline execution remains available for simple local development.
- `apps/scheduler`: PostgreSQL-polling automation evaluator. It may recommend or generate work; publishing is always operator-controlled.
- `packages/video-templates`: eight Remotion video compositions and five Remotion still compositions.
- `apps/desktop`: Electron application supervisor and macOS DMG/ZIP plus Windows NSIS packaging. The renderer has no Node.js access, rejects permissions and opens non-local navigation in the system browser.
- PostgreSQL/pgvector and Redis: Docker-only infrastructure, bound to localhost.
- FFmpeg/ffprobe, Remotion, llama.cpp, ComfyUI, Piper and faster-whisper: native processes so the host GPU is accessible.

## Generation routing

`LOCAL_FIRST` is the default and means free local models are attempted first. If the local text server is not running, credential-free development falls back to a clearly labelled deterministic mock. There is no hidden paid fallback.

| Capability | Default local implementation | Contract fallback |
| --- | --- | --- |
| Text, structured output, vision | Qwen3.5-4B Q4_K_M via llama.cpp | Deterministic mock |
| Embeddings | Qwen3-Embedding-0.6B Q8_0 | Deterministic mock |
| Images | SDXL Turbo FP16 | Deterministic mock |
| Video generation | LTX-Video 2B distilled FP8 via ComfyUI | Licensed/uploaded footage or deterministic mock |
| Speech to text | faster-whisper-small.en | Deterministic mock |
| Text to speech | Piper en_US-lessac-medium | Deterministic mock |
| Strategy power-up | Codex CLI, operator-triggered | Not required |

OpenAI and FastRouter adapters remain optional and disabled until the operator explicitly configures them.

## Safety boundaries

- UUID storage keys, SHA-256 duplicate detection, atomic promotion and canonical-path validation protect local media.
- Credentials are held by macOS Keychain or Windows Credential Manager; the database stores opaque references.
- Research URLs are data, not automatically fetched by the current release. Any future fetcher must retain the SSRF allow/deny boundary.
- Subprocesses are argument arrays. User text never becomes a shell command.
- Codex Power Mode uses `codex exec --ephemeral --sandbox read-only` inside an empty, app-owned directory.
- Automation cannot publish. Direct social posting is not part of this release.

## Persistence and recovery

PostgreSQL is the browser/development store. The packaged desktop app uses a private SQLite database to remove the Docker dependency and runs jobs inline while retaining the same schemas and guarded domain transitions. Cost and audit records are append-only. Render state persists with heartbeats, requeues interrupted work once, and stops after two failed attempts. Backup packages contain a database artifact, media archive, manifest and SHA-256 inventory.

## Desktop lifecycle

Electron enforces one app instance, chooses fixed localhost-only ports, starts the platform-native PyInstaller API sidecar and standalone Next.js server, optionally starts the detected ComfyUI workspace, and waits for health before showing the window. Normal close, `SIGINT` and `SIGTERM` all stop managed children; a four-second deadline force-terminates a stuck process. FFmpeg and ffprobe ship with the app, while model weights remain in a separately managed model root.

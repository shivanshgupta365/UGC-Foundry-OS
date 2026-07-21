# Implementation status

Updated: 2026-07-20

## Working vertical slices

- Monorepo, environment validation, localhost Docker services, native app commands and PowerShell equivalents.
- Full persisted domain model, baseline migration, two seeded brands, six audiences, products/offers, creators, eight video templates and five post templates.
- Brand/GTM/campaign/project CRUD, seven-decision quick create and the campaign/content invariant.
- Deterministic provider contracts, local-first routing, optional OpenAI/FastRouter adapters, cost/audit events and OS credential references.
- Ideas, Hook Lab data, versioned scripts, timed storyboards, platform variants and compliance review.
- UUID/SHA-256/atomic asset storage, upload/download, inline image/video/audio/PDF preview, local image/TTS/STT contracts and tracked ComfyUI workflow submission/output import.
- Persisted render jobs, retries/recovery, SSE progress, Remotion/FFmpeg rendering, ffprobe validation and thumbnails.
- Approval, multi-platform ZIP exports, analytics ingestion, deterministic recommendations and non-publishing automation rules.
- Backup/restore manifests and checksums.
- Next.js operator UI: command centre, quick create, projects, three-panel workspace, assets, render queue, analytics and system/model control.
- Dedicated Codex Automation Studio with existing-login detection, durable input-to-output runs, selectable structured quality gates, read-only ephemeral Codex execution, stage scores, audit records, cancellation/retry and generated-output/package proof. It is intentionally not a chat surface.
- Electron desktop shell with single-instance enforcement, isolated renderer, a separate secure Automation Studio window, app-private SQLite persistence, managed API/web/ComfyUI processes, native FFmpeg binaries and macOS/Windows installer targets.
- External local-model discovery so application updates do not duplicate the 20 GB Qwen, embedding, SDXL, LTX, Whisper and Piper bundle.
- macOS and PowerShell backup/restore scripts with manifests, SHA-256 verification, safe archive extraction and atomic SQLite promotion.

## Verification completed

- Python lint and backend suite: passed; 11 backend tests cover the full API flow, state guards, inline media, Codex stage application, storage/render and local-media/LTX workflow contracts.
- TypeScript lint/typecheck/test: passed across all 7 workspaces; web and template packages include executable Vitest suites.
- Full render matrix: 8 real H.264/AAC video templates and 5 real PNG post templates passed with manifests and ffprobe validation.
- Browser acceptance: image/video assets load inline, post carousels expose all seven slides, rendered videos play, and a real Codex-powered automation run completed generation, a 94-score script gate, a validated 30-second MP4, compliance/approval and publishing ZIP export.
- Recovery acceptance: restart persistence, stale-job recovery and byte-verified backup/restore passed.
- Local model acceptance: all 7 capability families are downloaded and reported ready; ComfyUI exposes all required LTX workflow nodes; Piper produced a real WAV.
- Updated packaged macOS acceptance: production UI, API health/dashboard, Automation Studio API/page, private database tables and clean shutdown passed. The rebuilt DMG passed image-integrity verification.

## Platform-specific release check

- The Windows NSIS target, PowerShell API sidecar, model setup, backup/restore and CI job are implemented. A real `.exe`, Windows Credential Manager check and RTX 4060 LTX inference measurement require running that job on Windows; macOS cannot truthfully validate a Windows-native PyInstaller binary or CUDA path.
- OpenAI and FastRouter smoke checks remain credential-gated and are intentionally non-blocking because the shipped default is free/local.

## Deliberate exclusions

- LTX-2.3 is not installed because the target RTX 4060 8 GB is below its official 32 GB VRAM minimum. LTX-Video 2B distilled FP8 is the target-compatible local video option.
- Paid avatar/generative-video vendors are contracts only until the operator selects a licensed vendor.
- Automatic social publishing, multi-user collaboration and SaaS billing are outside this release.

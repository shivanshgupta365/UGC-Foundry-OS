# Implementation status

Updated: 2026-07-22

## Implemented

- Desktop supervisor with random API/web/model ports, launch nonce, loopback binding, tray pause/resume/jobs/telemetry/autostart/shutdown and process-tree cancellation.
- SQLite migration `0003_production_pipeline` for recipes, runs, stage checkpoints, durable jobs/attempts/artifacts, approvals, audio, social accounts, publications, analytics, generation snapshots, experiments, product intakes, talent consent and model manifests.
- Nineteen-stage durable recipe engine with leases, heartbeats, idempotency, retry-this-stage, restart recovery and missed-run grace policy.
- Scene media generation/selection/assignment/staging plus a visual scene editor for reorder, asset, crop/focal point, trim, playback rate, duration, text, narration, camera motion, transition and scene-only regeneration.
- Piper narration, faster-whisper word alignment, grouped caption cues, Remotion subtitles, deterministic FFmpeg narration/music/SFX mixing, ducking, loudness normalization and silence checks. Video rendering now rejects a missing audio mix instead of creating a silent AAC track.
- Pre/post quality gates with persisted PASS/WARN/BLOCK evidence for assets, rights, claims, disclosure, captions, audio, codecs, dimensions, duration, black/frozen frames, silence and clipping.
- TikTok, Instagram and YouTube OAuth/publishing adapters with draft/direct/export modes, token references in OS keychain, receipts, polling, scheduling and safe fallback. TikTok uses bounded upload chunks, YouTube uses resumable 8 MiB chunks with status recovery, and Instagram media grants start the temporary tunnel only while required and close it after ingestion.
- Cancellation propagates through scene generation, Piper, faster-whisper, ComfyUI, FFmpeg and Remotion, with process-tree termination for managed subprocesses.
- Product URL intake with redirect-by-redirect SSRF controls, streaming size limits, local asset import and operator confirmation.
- Analytics normalization, generation snapshots, comparable-sample winner analysis, automatic per-platform next batches, concrete one-axis child mutations, parent/child lineage and duplicate fingerprints.
- Product intake, calendar, social account, publishing, automation monitor and scene editor desktop surfaces.
- Pinned model revisions/checksums/licenses, fresh migration check and pull-request CI.

## Verified in this checkout

- TypeScript typecheck across all workspaces.
- Python compile and Ruff lint.
- 26 backend tests, 4 web tests and 2 video-template tests.
- Fresh SQLite upgrade through migration `0003_production_pipeline` with 61 tables.
- Full monorepo lint, typecheck, test and optimized build.
- All 8 pinned local model files verified against the manifest checksums.
- Remotion smoke: 8 audible video templates and 5 post/carousel templates.
- Fresh-profile macOS Electron smoke with random ports, nonce, first-run migration, worker/scheduler startup and clean shutdown.

## Release gates still external

The codebase is not labelled production-ready until the target Windows RTX 4060 proof is completed: cold/warm generation, three real variants, VRAM pressure, cancellation, sleep/wake recovery, interrupted render recovery, scheduled tray execution, TikTok upload, analytics refresh and an eight-hour soak test. Platform OAuth app reviews/audits, real credentials, signed Windows installer and macOS Developer ID/notarization are external release prerequisites.

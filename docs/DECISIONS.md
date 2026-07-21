# Decisions

## ADR-001 — Local-first is a product guarantee

Free open/local models are the default for every generation capability. Cloud adapters are optional and visibly marked. Mock output remains explicitly labelled and never masquerades as a real provider result.

## ADR-002 — Lightweight LTX instead of LTX-2.3

The operator target is an RTX 4060 with 8 GB VRAM and 16 GB system RAM. LTX-2.3 requires materially more memory, so the installed video model is LTX-Video 2B 0.9.8 distilled FP8. Operator-uploaded licensed footage remains a first-class path.

## ADR-003 — Codex is an opt-in workflow quality layer

Codex CLI may improve named stages using the operator's ChatGPT sign-in. It is exposed as a dedicated pipeline monitor, not a chat surface. It is not the default generator and cannot silently spend credits. Every task is operator-initiated, schema-validated, ephemeral, read-only, sandboxed and persisted with provenance; deterministic app code applies the returned changes.

## ADR-004 — Render artifacts are evidence

A render job is not complete when a process exits. Completion requires an atomic output, ffprobe-verified dimensions/codecs/audio, a thumbnail and a persisted quality result.

## ADR-005 — Automation recommends but does not publish

The scheduler may create work and recommendations, but publishing always requires a separate operator decision. Direct social publishing is intentionally absent.

## ADR-006 — Desktop packages supervise native local services

The stable desktop surface is Electron around the same Next.js/FastAPI product, not a second product implementation. It supervises native sidecars on localhost, uses an app-private SQLite database, ships FFmpeg, and keeps the renderer sandboxed. This preserves the verified browser workflow while removing Docker and terminal setup for daily operation.

## ADR-007 — Model weights are installed once, outside application releases

The local stack is approximately 20 GB. Installers discover an operator-managed model root instead of bundling weights, so upgrades remain hundreds of megabytes and do not duplicate models. Readiness is verified per capability in the UI.

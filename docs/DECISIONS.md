# Architecture decisions

## ADR-001 — Desktop-only production runtime

Electron is the product control plane. There is no hosted scheduler or persistent cloud media store. SQLite and local files remain authoritative.

## ADR-002 — Local-only generation

Qwen/llama.cpp, SDXL, LTX-Video, Piper and faster-whisper are the production generation stack. Development may use a clearly labelled deterministic mock. Codex is development tooling, not a product dependency.

## ADR-003 — Durable checkpointed work

Every automation stage is a leased SQLite job with an idempotency key, attempt, heartbeat, timeout and artifact hashes. Recovery resumes the failed stage instead of restarting the campaign.

## ADR-004 — Quality evidence, not scores

PASS/WARN/BLOCK checks and their evidence decide render/publishing eligibility. File validity alone never produces a quality claim.

## ADR-005 — Approval is the default boundary

Export, draft and direct are separate modes. Direct publication requires an explicit approval and consent snapshot by default. Provider restrictions degrade to draft or export.

## ADR-006 — Temporary public transport only

Media stays local. A single approved artifact can receive a short-lived, one-time, tokenized HTTPS grant only when a platform must fetch it, after which the grant and tunnel close.

## ADR-007 — Controlled learning

Winners require comparable platform/objective/window samples and thresholds. Each generated child mutates one axis, records parent lineage and is rejected when its creative fingerprint duplicates existing work.

## ADR-008 — Reproducible native release

Model revisions/checksums/licenses, Python/Node lockfiles, migrations and CI are versioned. Native installers are built and tested on their target OS; Windows RTX 4060 proof is a release gate, not inferred from macOS.

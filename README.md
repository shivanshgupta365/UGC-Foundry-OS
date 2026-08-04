# UGC Foundry OS

**Desktop-native content automation for posts, reels, TikToks, Instagram Reels and YouTube Shorts.**

UGC Foundry OS is a local-first automation system for turning a product URL or campaign brief into platform-ready creative. It plans variants, generates scene media, produces narration and captions, renders native formats, blocks unsafe or broken outputs, routes human approval and learns from performance data.

It is built in the same product category as Reel Farm, but designed for a desktop operator running multiple brands and social accounts without cloud media storage.

[Download the macOS app from the latest private release](https://github.com/shivanshgupta365/UGC-Foundry-OS/releases/latest)

![Desktop command center](docs/readme-assets/desktop-command-center.png)

## Product Screens

![Local generation workspace](docs/readme-assets/local-generation.png)

![Vertical video render](docs/readme-assets/vertical-video-render.png)

![Product carousel render](docs/readme-assets/product-carousel.png)

![Framework post render](docs/readme-assets/framework-infographic.png)

## What It Builds

- TikTok, Instagram Reels and YouTube Shorts videos.
- Instagram feed videos, static posts and carousel posts.
- Product-to-campaign flows from URL, brief, screenshots, brand kit and approved claims.
- Controlled creative variants across hook, CTA, opening frame, scene asset, voice, duration and platform format.
- Durable recurring automation recipes with approval gates, schedule recovery and stage-level retry.
- Platform publishing paths for export-only, platform draft and approval-gated direct publishing.
- Analytics attribution that ties results back to the exact hook, script, asset, actor, voice, template, model revision and generation settings.

## Architecture

UGC Foundry OS is desktop-only. The Electron tray application is the process supervisor and the user-facing packaged app.

- `apps/desktop`: Electron supervisor, tray controls, random loopback ports, launch nonce, app packaging and process shutdown.
- `apps/web`: Next.js operator interface for campaigns, recipes, calendar, scene editing, publishing, approvals and analytics.
- `apps/api`: FastAPI backend, SQLite persistence, model orchestration, media staging, quality gates and platform adapters.
- `apps/render-worker`: durable local worker with stage leases, checkpoints, retries, cancellation and crash recovery.
- `apps/scheduler`: recurring recipe evaluator, missed-run policy, publication polling and analytics sync.
- `packages/video-templates`: Remotion video and post templates with real scene assets, animated captions, platform-safe layouts and audio manifests.
- `config/model-manifest.json`: pinned local model revisions, checksums and licensing metadata.

The API binds to a random loopback-only port and requires a per-launch bearer nonce. Tokens are stored through the OS keychain; the database stores only keychain references and expiry metadata.

## Thought Process

The product is designed around one constraint: the operator should be able to run the whole creative factory from their own machine.

That means SQLite is the desktop source of truth, media stays local, generation is local-only, and every long-running operation is recoverable. Background tasks are not enough for this product, because a real content pipeline can fail at scene generation, narration, captions, render, upload, processing, publishing or analytics import. Each stage therefore has its own checkpoint, lease, attempt count, artifact records and retry path.

The creative system avoids fake quality scores. It stores concrete `PASS`, `WARN` and `BLOCK` checks with evidence: missing rights, unsupported claims, silent narration, missing captions, black frames, frozen frames, text overflow, invalid aspect ratio, clipping and missing synthetic disclosure.

## Creative Loop

```mermaid
flowchart LR
  A["Product URL or campaign brief"] --> B["Product and brand intake"]
  B --> C["Variant planning"]
  C --> D["Script and storyboard"]
  D --> E["Scene media generation"]
  E --> F["Narration and captions"]
  F --> G["Audio mix"]
  G --> H["Quality gates"]
  H --> I["Render"]
  I --> J["Human approval"]
  J --> K["Publish or export"]
  K --> L["Analytics import"]
  L --> M["Winner analysis"]
  M --> C
```

## Desktop App Download

The macOS application is distributed through the private GitHub Releases page:

- Latest release: [UGC Foundry OS releases](https://github.com/shivanshgupta365/UGC-Foundry-OS/releases/latest)
- Current macOS artifact name: `UGC-Foundry-OS-0.1.0-arm64.dmg`
- Build target: Apple Silicon macOS
- Signing state: ad-hoc signed for local/private distribution

Because this build is not Apple Developer ID notarized, macOS may require first launch through **Control-click -> Open**.

## Desktop Development

Requirements:

- Node.js 22+
- pnpm 11.9
- Python 3.11
- FFmpeg and ffprobe
- Local model stack for llama.cpp, ComfyUI, SDXL/LTX, Piper and faster-whisper

```bash
cp .env.example .env
make setup
make models
pnpm desktop:dev
```

The tray app starts the private API and web server on random ports. Use the tray menu to open the workspace, pause or resume automation, inspect jobs and resource use, configure launch-at-login or shut down all child processes.

Build native installers on their target operating system:

```bash
pnpm desktop:mac
```

```powershell
pnpm desktop:windows
```

## Core Acceptance Path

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

## Production Notes

The current checkout includes the desktop pipeline, packaging, local render smoke tests and release documentation. It is not labelled production-ready until the target Windows RTX 4060 proof, platform OAuth app reviews, real publishing credentials, TikTok/Meta/Google audit gates, signed Windows installer and macOS Developer ID notarization are completed.

See [docs/operator-guide.md](docs/operator-guide.md), [docs/architecture.md](docs/architecture.md), [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md), [docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md), and [docs/TEST_RESULTS.md](docs/TEST_RESULTS.md).

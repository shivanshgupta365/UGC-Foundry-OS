# Operator guide

## Install the desktop app

On Apple silicon, open `apps/desktop/release/UGC-Foundry-OS-0.1.0-arm64.dmg`, drag **UGC Foundry OS** to Applications, then use **Open** from Finder's context menu the first time. The local development build is not notarized.

On Windows, build the NSIS installer on the target machine with `pnpm desktop:windows` or download the `ugc-foundry-windows` artifact from the Desktop release workflow. The installer creates Start menu and optional desktop shortcuts and allows a custom install directory.

The desktop shell manages its API, production web server and ComfyUI child process. Operator data lives in `~/Library/Application Support/UGC Foundry OS` on macOS or `%APPDATA%\UGC Foundry OS` on Windows. Keep downloaded models in `Desktop/UGC Foundry OS/models`, or set `UGC_FOUNDRY_MODEL_ROOT` before launch. Models are intentionally not copied into each installer.

## Start the system

macOS:

```bash
cp .env.example .env
make setup
make models
make dev
```

Windows PowerShell:

```powershell
Copy-Item .env.example .env
scripts/setup/setup.ps1
scripts/setup/download-models.ps1
scripts/setup/dev.ps1
```

Open `http://127.0.0.1:3000`. Start the local Qwen endpoint separately with `scripts/setup/start-local-text.sh` or `scripts/setup/start-local-text.ps1`. Start ComfyUI only when an image/video workflow requires it.

## Complete campaign flow

1. In Campaigns, choose **New campaign** and answer the seven binding decisions: brand, product, audience, offer, goal, funnel stage and pain/desire. Choose the platform and output pack.
2. Open one of the three generated projects. Select **Generate strategy → storyboard**. Every generated item retains the campaign invariant and records provider, model, locality, latency and estimated cost.
3. Compare scored hooks, edit the versioned script, and inspect the timed storyboard.
4. Upload operator-licensed assets or generate local media. Synthetic actors/narration remain disclosed.
5. Move the project to **Ready to render**, create a preview, and wait for the persisted render job to complete.
6. In Review, run compliance and approve. Blocking issues cannot be bypassed silently.
7. Build the ZIP. It contains media, publishing metadata, alt text, project/hypothesis summary and cost report.
8. Record real platform metrics. Generate explainable recommendations and variations from the observed pattern.

## Codex Automation Studio

Codex is an optional quality layer inside the production pipeline, not a chat page. Open **Automation Studio** from the sidebar or a project, then use **Open separate window** when you want the dedicated desktop workspace. Select a project, full pipeline or stage improvement, quality target, render quality and the strategy/hook/script/storyboard/media/render/metadata gates to run. The persisted monitor shows each stage, quality score, failure and output; completed runs expose the real video or carousel plus the publishing ZIP.

Each Codex quality gate receives structured project state, returns schema-validated replacement fields and records an audit event. Codex runs read-only and isolated; deterministic application code performs approved record changes, rendering and packaging. It does not replace local generation, edit the source repository, publish content, or run without an operator starting the workflow.

To sign in on another machine, install Codex CLI and run `codex login`. The browser sign-in is completed by the operator; UGC Foundry never reads or copies the underlying credential.

Assets and Render Queue show playable inline previews. Click an asset to open the full-size preview. Completed post jobs have previous/next controls and direct slide thumbnails; completed video jobs use the native player with a generated cover.

## Recovery

- Failed render: inspect the recorded error and retry once. After two attempts the job requires operator review.
- App restart: interrupted render jobs become `RETRYING` or `FAILED` depending on attempt count.
- Backup: run `make backup`; retain the printed directory.
- Restore: stop the app, run `make restore BACKUP=/absolute/path/to/backup`, then restart.
- Windows backup: stop the desktop app and run `scripts/backup/backup.ps1`.
- Windows restore: stop the app and run `scripts/backup/restore.ps1 -SourceDirectory C:\path\to\backup`.
- Diagnostics: run `make diagnostics` and confirm the browser, API, database, Redis, disk, FFmpeg and model paths.

## Local video generation

Assets contains an **LTX-Video 2B** panel. Start ComfyUI with `make comfyui` or let the packaged app start the workspace runtime. Prompts, dimensions, frame count and seed are submitted as a validated API workflow; dimensions must be multiples of 32 and frame count must be `8n + 1`. Use the short/low-resolution defaults on an RTX 4060 and increase them only after observing VRAM. Uploaded licensed footage remains the most predictable production path.

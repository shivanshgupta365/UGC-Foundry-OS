# Desktop operator guide

## Start

Install the local models with `make models`, then run `pnpm desktop:dev` or install a native build. Daily operation uses the tray app; separate API, web, llama.cpp, ComfyUI, worker or scheduler terminals are not required.

The tray menu shows queued/running jobs and RAM/VRAM, supports pause/resume, launch-at-login, logs and clean shutdown. Scheduled work runs only while the app is running and the computer is awake.

## Build a campaign

1. Open **Product URL intake**, enter the public product page, review extracted facts/assets/claims and confirm product truth.
2. Configure brands, products, audiences, offers, approved claims, disallowed claims, logos, fonts and voice rules.
3. Open **Automation Studio** and create a recipe: platforms, formats, hooks, variant count/axes, cadence/timezone, approval mode, connected accounts and runtime budget.
4. Run the recipe. Every one of the nineteen stages persists its checkpoint and can be retried independently.
5. Open each project workspace. Assign or regenerate each scene asset, then adjust crop/focal point, trim, speed, duration, captions, narration, motion and transition.
6. Inspect narration audio and aligned word/caption counts. Rendering remains blocked until required assets, rights, voice, caption timing and claims pass.
7. Review the completed platform-native render and quality evidence. Approve or reject the publication request.
8. In **Publishing**, choose export, platform draft or direct. Direct mode requires explicit consent for that publication.
9. Use **Content calendar** to pause/resume recipes and review upcoming recipe/publication events.
10. After publication, analytics sync creates immutable snapshots and winner analysis only compares equivalent platform/objective/window samples.

## Recovery

- Restart: expired durable leases return to the queue automatically.
- Retry: use retry-this-stage; upstream artifacts are retained and changed inputs invalidate downstream work.
- Cancel: cancellation requests terminate FFmpeg/Remotion/model process groups, not just the database row.
- Missed schedule: occurrences within the grace window run once; older occurrences are skipped and recorded, never burst-replayed.
- Instagram tunnel failure: publication becomes export-only and keeps the local approved artifact.
- Backup: stop the app and use `make backup` or the PowerShell backup script; restore only while the app is stopped.

## Platform setup

- TikTok: register Content Posting API scopes, configure the desktop OAuth callback, complete app audit for public direct posting.
- Instagram: connect a Professional account, configure Meta content publishing/insights scopes and a stable verified domain for temporary media grants.
- YouTube: configure upload/read/analytics scopes and complete API project verification for non-private publishing.

All refresh/access tokens are stored by reference in the OS keychain, never in SQLite.

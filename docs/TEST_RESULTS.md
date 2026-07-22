# Test results

## 2026-07-22 implementation checkpoint

| Check | Result |
| --- | --- |
| Python Ruff + compileall | Pass |
| Backend tests | Pass — 26 tests, including durable recovery, scheduling, nonce enforcement, quality blocking, caption timing, TikTok chunk planning and real FFmpeg narration/music/SFX mixing |
| Web tests | Pass — 4 tests |
| Video-template tests | Pass — 2 tests |
| TypeScript typecheck | Pass — all 7 workspaces |
| Fresh SQLite migration | Pass through `0003_production_pipeline`; 61 tables |
| Model manifest integrity | Pass — all 8 pinned local runtime files match revision/checksum metadata in the approximately 20 GB model bundle |
| Full monorepo lint/typecheck/test/build | Pass |
| Remotion render smoke | Pass — 8 video templates with an audible audio fixture plus 5 post/carousel templates |
| macOS desktop tray smoke | Pass from fresh user data — random ports, nonce-protected API, migrated database, dashboard, Automation Studio, worker, scheduler and clean shutdown |
| Packaged macOS app/DMG | Pass — standalone Next.js dependencies are bundle-relative, strict ad-hoc signature verification passes, DMG checksum is valid, and a fresh-profile packaged smoke launch reaches dashboard and Automation Studio |
| Windows RTX 4060 production suite | Not run — release blocker |
| Live TikTok upload/analytics | Not run — credentials/audit required |
| Instagram/YouTube live publication | Not run — credentials/domain/app review required |

This file records evidence, not aspirations. The local macOS result does not certify external platform APIs, Windows GPU behavior, signed installers or an eight-hour soak.

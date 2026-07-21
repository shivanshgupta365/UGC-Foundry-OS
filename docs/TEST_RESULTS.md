# Test results

## 2026-07-20 updated macOS release candidate

| Check | Result |
| --- | --- |
| `ruff check apps/api/src apps/api/tests` | Pass |
| `pytest` | Pass — 11 tests |
| Web component tests | Pass — 4 assertions including media type routing |
| `pnpm lint` / `pnpm typecheck` | Pass |
| `pnpm build` | Pass — all 7 workspaces |
| FastAPI health/dashboard/seed/models/Codex smoke | Pass |
| Fresh database migration | Pass through `0002_pipeline_studio` |
| Generated OpenAPI TypeScript client | Pass, including inline previews, tracked local-video jobs and Automation Studio |
| Full Remotion/FFmpeg render matrix | Pass — 8 MP4 videos and 5 PNG posts |
| Artifact quality | Pass — H.264/AAC, dimensions, duration, audio, thumbnail and manifest checks |
| Browser media preview | Pass — image natural width 1080, video readyState 4, seven-slide post carousel and full-size modal |
| Codex Automation Studio acceptance | Pass — real CLI sign-in, structured script gate score 94, six persisted stages, 30-second H.264/AAC render, compliance/approval and ZIP |
| Backup/restore | Pass — record counts and artifact SHA-256 hashes preserved |
| ComfyUI/LTX contract | Pass — server start, model discovery, 10 required node classes and API workflow validation |
| Piper TTS | Pass — real 2.59-second WAV |
| Updated packaged macOS cold start | Pass — API health/dashboard, main UI, Automation Studio API/page and private SQLite tables |
| Packaged macOS shutdown | Pass — managed ports `32100`, `32101` and `8188` released |
| DMG integrity | Pass — `hdiutil verify`, 394,799,934 bytes, SHA-256 `4c22b09ee61df6ec3c2b36684e322ef06909ec08f85bd552d84c3bed29dc99af` |
| Windows NSIS workflow | Static/build-path validation complete; native run required on Windows |

Release artifacts and test evidence are under `apps/desktop/release`, `output/render-smoke`, `output/playwright`, `data/renders` and `data/exports`. The backend TestClient deprecation warning is upstream and does not affect runtime behavior.

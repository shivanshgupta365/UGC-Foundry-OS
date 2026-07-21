# Known issues

- The first Remotion render downloads a headless Chrome runtime and therefore takes longer than later renders.
- Local SDXL, faster-whisper and Piper endpoints require the `local-media` Python extra; the base install keeps these large runtime dependencies optional.
- LTX-Video 2B and its audited API workflow are installed, but full inference is intentionally deferred to the Windows RTX target; the 8 GB shared-memory Mac is not a safe performance proxy. LTX-2.3 is too large for the target RTX 4060 8 GB.
- ComfyUI's optional workflow-template gallery is not installed because it pulls a large preview-media package. The required runtime, frontend, LTX nodes and checked-in API workflow work without that gallery; startup logs its upstream advisory.
- A local text model file and a running llama.cpp server are separate readiness states. System & Models reports the file; generation falls back to an explicitly labelled mock if the endpoint is offline.
- PostgreSQL backup/restore needs Docker running. Packaged desktop backup/restore uses its private SQLite database and must be run while the app is stopped.
- The macOS DMG is an unsigned local build. Finder's context-menu **Open** is required once; public distribution needs an Apple Developer ID and notarization.
- Codex quality gates require an existing `codex login` and network access. Local generation, rendering, asset preview and packaging remain available without Codex.
- A Windows installer cannot be cross-validated on macOS. The NSIS target and Windows CI job are present, but the `.exe`, Credential Manager and CUDA/LTX checks must be produced on a Windows runner.

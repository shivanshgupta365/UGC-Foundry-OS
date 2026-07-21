# Known issues and external gates

- Windows RTX 4060 end-to-end and eight-hour soak proof has not yet been run from this macOS checkout.
- TikTok public direct posting depends on app audit. Unaudited direct posts are forced to the account's allowed private visibility.
- YouTube uploads from unverified API projects remain private until Google verification.
- Instagram publishing requires a verified public domain and temporary Cloudflare Tunnel. If unavailable, the publication falls back to export-only.
- OAuth credentials, platform reviews, rate limits and real analytics access must be supplied by the operator.
- SDXL Turbo uses the Stability AI Community License. LTX-Video 0.9.8 uses the LTXV Open Weights License 0.X with use restrictions, disclosure duties and commercial terms for entities at or above its revenue threshold. Review [config/model-manifest.json](../config/model-manifest.json) before distribution.
- The first Remotion run may download a browser runtime. Release packaging should freeze that browser rather than depending on first-run network access.
- The current macOS installer is not a public signed/notarized release. Windows signing also requires external certificates.
- LTX-Video 2B is the 8 GB target; generation quality is lower than larger video models and uploaded licensed footage remains the most predictable production source.
- Real platform contracts are implemented but cannot be truthfully certified without approved developer applications and live accounts.

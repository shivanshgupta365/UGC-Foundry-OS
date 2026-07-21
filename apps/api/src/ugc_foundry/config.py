from functools import lru_cache
from pathlib import Path

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(REPO_ROOT / ".env", REPO_ROOT / "apps/api/.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    api_port: int = 8000
    database_url: str = f"sqlite:///{REPO_ROOT / 'data/ugc_foundry.db'}"
    data_root: Path = REPO_ROOT / "data"
    resource_root: Path = REPO_ROOT
    inline_jobs: bool = False
    provider_mode: str = "LOCAL_ONLY"

    openai_api_key: str | None = None
    openai_text_model: str = "gpt-5.6"
    openai_image_model: str = "gpt-image-2"
    openai_tts_model: str = "gpt-4o-mini-tts"
    openai_transcription_model: str = "gpt-4o-transcribe"
    openai_embedding_model: str = "text-embedding-3-small"

    fastrouter_api_key: str | None = None
    fastrouter_base_url: str = "https://api.fastrouter.ai/api/v1"
    fastrouter_text_model: str = "openai/gpt-5.6"

    local_openai_base_url: str = "http://127.0.0.1:11434/v1"
    local_openai_api_key: str = "local"
    local_text_model: str | None = "qwen3.5-4b"
    local_text_model_path: Path = REPO_ROOT / "models/qwen3.5-4b/Qwen3.5-4B-Q4_K_M.gguf"
    local_vision_projector_path: Path = REPO_ROOT / "models/qwen3.5-4b/mmproj-F16.gguf"
    local_embedding_model_path: Path = REPO_ROOT / "models/qwen3-embedding-0.6b/Qwen3-Embedding-0.6B-Q8_0.gguf"
    local_image_model_path: Path = REPO_ROOT / "models/sdxl-turbo/sd_xl_turbo_1.0_fp16.safetensors"
    local_video_model_path: Path = REPO_ROOT / "models/ltx-video-2b/ltxv-2b-0.9.8-distilled-fp8.safetensors"
    local_video_text_encoder_path: Path = REPO_ROOT / "models/ltx-video-2b/text-encoder-download/split_files/text_encoders/t5xxl_fp8_e4m3fn_scaled.safetensors"
    local_stt_model_path: Path = REPO_ROOT / "models/faster-whisper-small-en"
    local_tts_model_path: Path = REPO_ROOT / "models/piper/en/en_US/lessac/medium/en_US-lessac-medium.onnx"
    comfyui_base_url: str = "http://127.0.0.1:8188"

    tiktok_client_key: str | None = None
    tiktok_client_secret: str | None = None
    google_client_id: str | None = None
    google_client_secret: str | None = None
    meta_app_id: str | None = None
    meta_app_secret: str | None = None
    oauth_redirect_base: str | None = None
    public_media_base_url: str | None = None
    cloudflared_path: str = "cloudflared"
    api_bearer_nonce: str | None = None
    scheduler_poll_seconds: float = Field(default=15, ge=1, le=300)
    missed_run_grace_minutes: int = Field(default=360, ge=0, le=10080)

    # Development tooling only. Codex is never part of the production media pipeline.
    codex_cli_enabled: bool = False
    codex_cli_path: str = "codex"
    codex_model: str | None = None
    codex_timeout_seconds: int = Field(default=900, ge=30, le=3600)

    daily_budget_usd: float = Field(default=10, ge=0)
    project_budget_usd: float = Field(default=5, ge=0)
    render_concurrency: int = Field(default=1, ge=1, le=4)

    @model_validator(mode="after")
    def resolve_repo_relative_paths(self) -> "Settings":
        for name in (
            "data_root",
            "resource_root",
            "local_text_model_path",
            "local_vision_projector_path",
            "local_embedding_model_path",
            "local_image_model_path",
            "local_video_model_path",
            "local_video_text_encoder_path",
            "local_stt_model_path",
            "local_tts_model_path",
        ):
            value = getattr(self, name)
            if not value.is_absolute():
                setattr(self, name, (REPO_ROOT / value).resolve())
        return self

    @property
    def asset_root(self) -> Path:
        return self.data_root / "assets"

    @property
    def render_root(self) -> Path:
        return self.data_root / "renders"

    @property
    def export_root(self) -> Path:
        return self.data_root / "exports"

    @property
    def temp_root(self) -> Path:
        return self.data_root / "temp"

    @property
    def codex_sandbox_root(self) -> Path:
        return self.data_root / "codex-sandbox"


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    for directory in (
        settings.asset_root,
        settings.render_root,
        settings.export_root,
        settings.temp_root,
        settings.data_root / "backups",
        settings.data_root / "logs",
        settings.codex_sandbox_root,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    return settings

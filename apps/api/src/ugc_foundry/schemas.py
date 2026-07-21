import uuid
from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Paginated(BaseModel, Generic[T]):
    items: list[T]
    page: int = 1
    page_size: int = 50
    total: int


class ProblemDetails(BaseModel):
    type: str = "about:blank"
    title: str
    status: int
    detail: str
    instance: str | None = None
    request_id: str | None = None
    errors: list[dict[str, Any]] = Field(default_factory=list)


class JobReceipt(BaseModel):
    id: uuid.UUID
    status: str
    progress: float = 0
    stream_url: str


class CostEstimate(BaseModel):
    currency: str = "USD"
    estimated_cost: float
    spent_to_date: float
    budget: float
    allowed: bool
    reason: str


class QualityResult(BaseModel):
    status: Literal["PASS", "WARN", "BLOCK"]
    score: float
    issues: list[dict[str, Any]]


class ProviderResult(BaseModel, Generic[T]):
    provider: str
    model: str
    locality: Literal["LOCAL", "CLOUD", "MOCK"]
    paid: bool
    latency_ms: int
    estimated_cost: float
    prompt_version: str
    output: T


class BrandCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    voice: list[str] = Field(default_factory=list)
    target_countries: list[str] = Field(default_factory=lambda: ["US"])
    visual_style: dict[str, Any] = Field(default_factory=dict)


class BrandRead(BrandCreate, ORMModel):
    id: uuid.UUID
    banned_phrases: list[str] = Field(default_factory=list)
    cta_rules: dict[str, Any] = Field(default_factory=dict)
    compliance_rules: dict[str, Any] = Field(default_factory=dict)


class AudienceCreate(BaseModel):
    brand_id: uuid.UUID
    name: str
    demographics: dict[str, Any] = Field(default_factory=dict)
    geography: list[str] = Field(default_factory=lambda: ["US"])
    pains: list[str] = Field(default_factory=list)
    desired_outcomes: list[str] = Field(default_factory=list)
    objections: list[str] = Field(default_factory=list)
    platforms: list[str] = Field(default_factory=list)
    language_style: str = ""


class AudienceRead(AudienceCreate, ORMModel):
    id: uuid.UUID


class ProductCreate(BaseModel):
    brand_id: uuid.UUID
    name: str
    description: str
    category: str = "digital product"
    problem_solved: str
    features: list[str] = Field(default_factory=list)
    benefits: list[str] = Field(default_factory=list)
    differentiators: list[str] = Field(default_factory=list)
    approved_claims: list[str] = Field(default_factory=list)
    disallowed_claims: list[str] = Field(default_factory=list)
    landing_page_url: str | None = None


class ProductRead(ProductCreate, ORMModel):
    id: uuid.UUID


class OfferCreate(BaseModel):
    product_id: uuid.UUID
    name: str
    description: str = ""
    price: float = Field(default=0, ge=0)
    currency: str = "USD"
    cta: str = "Learn more"
    destination_url: str | None = None


class OfferRead(OfferCreate, ORMModel):
    id: uuid.UUID


class QuickCreateRequest(BaseModel):
    brand_id: uuid.UUID
    product_id: uuid.UUID
    audience_id: uuid.UUID
    offer_id: uuid.UUID
    goal: str
    funnel_stage: str
    pain_or_desire: str
    platforms: list[str] = Field(min_length=1)
    formats: list[str] = Field(min_length=1)
    style: str = "credible, direct, creator-native"
    variations: int = Field(default=3, ge=1, le=20)


class CampaignRead(ORMModel):
    id: uuid.UUID
    brand_id: uuid.UUID
    product_id: uuid.UUID
    audience_id: uuid.UUID
    offer_id: uuid.UUID
    name: str
    goal: str
    funnel_stage: str
    pain_or_desire: str
    cta: str
    hypothesis: str
    platforms: list[str]
    formats: list[str]
    status: str


class ProjectRead(ORMModel):
    id: uuid.UUID
    campaign_id: uuid.UUID
    name: str
    format: str
    platform: str
    state: str
    content_declaration: str
    selected_hook_id: uuid.UUID | None
    current_script_id: uuid.UUID | None
    storyboard_id: uuid.UUID | None
    creator_id: uuid.UUID | None
    estimated_cost: float
    actual_cost: float


class ResearchCreate(BaseModel):
    campaign_id: uuid.UUID
    item_type: str = "NOTE"
    title: str
    content: str
    source_url: HttpUrl | None = None
    verification_status: Literal["VERIFIED", "UNVERIFIED"] = "UNVERIFIED"
    citations: list[dict[str, Any]] = Field(default_factory=list)


class IdeaRead(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    angle: str
    recommended_format: str
    evidence_requirement: str
    scores: dict[str, float]
    status: str


class HookRead(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    framework: str
    text: str
    scores: dict[str, float]
    favourite: bool
    selected: bool


class ScriptUpdate(BaseModel):
    sections: list[dict[str, Any]]
    full_text: str
    cta: str
    tone: str = "natural"
    change_reason: str = "operator edit"


class ScriptRead(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    sections: list[dict[str, Any]]
    full_text: str
    duration_seconds: float
    word_count: int
    cta: str
    tone: str
    claim_warnings: list[str]
    version_number: int


class SceneRead(ORMModel):
    id: uuid.UUID
    scene_number: int
    duration_seconds: float
    narration: str
    on_screen_text: str
    visual_description: str
    asset_id: uuid.UUID | None
    camera_motion: str
    transition: str
    caption_style: str
    evidence_source: str | None
    config: dict[str, Any]


class StoryboardRead(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    title: str
    duration_seconds: float
    version_number: int
    scenes: list[SceneRead]


class MetricsCreate(BaseModel):
    platform: str
    views: float = Field(default=0, ge=0)
    reach: float = Field(default=0, ge=0)
    likes: float = Field(default=0, ge=0)
    comments: float = Field(default=0, ge=0)
    shares: float = Field(default=0, ge=0)
    saves: float = Field(default=0, ge=0)
    watch_time: float = Field(default=0, ge=0)
    average_percentage_viewed: float = Field(default=0, ge=0, le=100)
    completion_rate: float = Field(default=0, ge=0, le=100)
    link_clicks: float = Field(default=0, ge=0)
    leads: float = Field(default=0, ge=0)
    purchases: float = Field(default=0, ge=0)
    revenue: float = Field(default=0, ge=0)


class RenderCreate(BaseModel):
    template_slug: str
    quality: Literal["PREVIEW", "FINAL"] = "PREVIEW"
    duration_seconds: float = Field(default=30, ge=2, le=180)
    caption_style: str = "foundry-bold"
    music_volume: float = Field(default=0.16, ge=0, le=1)
    voice_volume: float = Field(default=1, ge=0, le=1)
    motion_intensity: float = Field(default=0.65, ge=0, le=1)


class ExportManifest(BaseModel):
    package_id: uuid.UUID
    project_id: uuid.UUID
    created_at: datetime
    files: list[dict[str, Any]]
    platforms: list[str]
    cost_report: dict[str, Any]
    project_summary: dict[str, Any]


class ProviderSecretWrite(BaseModel):
    provider: Literal["openai", "fastrouter"]
    api_key: str = Field(min_length=8)


class StatusTransition(BaseModel):
    target_state: str
    reason: str = "operator action"


class CodexPowerRequest(BaseModel):
    task_type: Literal["CAMPAIGN_STRATEGY", "RESEARCH_BRIEF", "CREATIVE_REVIEW", "WINNER_VARIATIONS", "WORKFLOW_IMPROVEMENT"]
    prompt: str = Field(min_length=10, max_length=12000)
    context: dict[str, Any] = Field(default_factory=dict)


class PipelineRunCreate(BaseModel):
    project_id: uuid.UUID
    run_type: Literal["FULL_PIPELINE", "IMPROVE_STAGE"] = "FULL_PIPELINE"
    operator_input: str = Field(default="Build the strongest credible version for the linked campaign.", min_length=10, max_length=8000)
    use_codex: bool = False
    quality_target: Literal["DRAFT", "POLISHED", "CAMPAIGN_READY"] = "POLISHED"
    render_quality: Literal["PREVIEW", "FINAL"] = "PREVIEW"
    improvement_stages: list[Literal["STRATEGY", "HOOK", "SCRIPT", "STORYBOARD", "MEDIA", "RENDER", "METADATA"]] = Field(
        default_factory=lambda: ["STRATEGY", "HOOK", "SCRIPT", "STORYBOARD", "MEDIA", "RENDER", "METADATA"]
    )

    @model_validator(mode="after")
    def validate_pipeline_stages(self) -> "PipelineRunCreate":
        self.improvement_stages = list(dict.fromkeys(self.improvement_stages))
        if self.run_type == "IMPROVE_STAGE" and not self.improvement_stages:
            raise ValueError("Choose at least one workflow stage to improve")
        return self


class LocalImageRequest(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    width: int = Field(default=1024, ge=256, le=1536)
    height: int = Field(default=1024, ge=256, le=1536)
    seed: int = Field(default=42, ge=0)


class LocalSpeechRequest(BaseModel):
    text: str = Field(min_length=1, max_length=12000)


class LocalVideoRequest(BaseModel):
    prompt: str = Field(min_length=20, max_length=4000)
    negative_prompt: str = Field(
        default="low quality, distorted anatomy, motion smear, text, watermark",
        max_length=1000,
    )
    width: int = Field(default=512, ge=256, le=1024)
    height: int = Field(default=320, ge=256, le=1024)
    frames: int = Field(default=49, ge=9, le=241)
    fps: float = Field(default=24, ge=8, le=60)
    seed: int = Field(default=42, ge=0, le=0xFFFFFFFFFFFFFFFF)

    @model_validator(mode="after")
    def validate_ltx_shape(self) -> "LocalVideoRequest":
        if self.width % 32 or self.height % 32:
            raise ValueError("LTX width and height must be multiples of 32")
        if (self.frames - 1) % 8:
            raise ValueError("LTX frame count must be 8n + 1")
        return self


class LocalWorkflowRequest(BaseModel):
    workflow: dict[str, Any]


class PostRenderRequest(BaseModel):
    template_slug: Literal[
        "educational-carousel",
        "product-carousel",
        "framework-infographic",
        "quote-post",
        "story-sequence",
    ] = "educational-carousel"
    slide_count: int = Field(default=7, ge=6, le=10)


class AutomationRecipeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=220)
    brand_id: uuid.UUID
    product_id: uuid.UUID
    campaign_objective: str = Field(min_length=2, max_length=160)
    brief: str = Field(default="", max_length=12000)
    platforms: list[Literal["tiktok", "instagram", "youtube"]] = Field(min_length=1)
    formats: list[str] = Field(default_factory=lambda: ["vertical-video"], min_length=1)
    hook_bank: list[str] = Field(default_factory=list)
    variant_count: int = Field(default=3, ge=1, le=20)
    variant_dimensions: list[Literal["hook", "cta", "opening_frame", "asset", "voice", "duration", "format"]] = Field(
        default_factory=lambda: ["hook", "opening_frame", "cta"]
    )
    provider_settings: dict[str, Any] = Field(default_factory=lambda: {"mode": "LOCAL_ONLY"})
    cadence: dict[str, Any] = Field(default_factory=lambda: {"type": "MANUAL", "missed_run": "WITHIN_GRACE"})
    timezone: str = "UTC"
    approval_mode: Literal["EXPORT_ONLY", "PLATFORM_DRAFT", "APPROVAL_REQUIRED"] = "APPROVAL_REQUIRED"
    budget: dict[str, Any] = Field(default_factory=lambda: {"max_runtime_minutes": 180, "max_cost_usd": 0})
    connected_account_ids: list[uuid.UUID] = Field(default_factory=list)
    next_run_at: datetime | None = None


class AutomationRecipeUpdate(BaseModel):
    state: Literal["ACTIVE", "PAUSED", "PAUSED_FAILURE"] | None = None
    cadence: dict[str, Any] | None = None
    timezone: str | None = None
    next_run_at: datetime | None = None


class ApprovalDecision(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    notes: str = Field(default="", max_length=4000)


class PublicationCreate(BaseModel):
    project_id: uuid.UUID
    social_account_id: uuid.UUID | None = None
    platform: Literal["tiktok", "instagram", "youtube"]
    mode: Literal["EXPORT_ONLY", "DRAFT", "DIRECT"] = "EXPORT_ONLY"
    scheduled_for: datetime | None = None
    consent: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class PublicationUpdate(BaseModel):
    scheduled_for: datetime | None = None
    status: Literal["SCHEDULED", "CANCELLED", "PENDING_APPROVAL"] | None = None


class SceneUpdate(BaseModel):
    scene_number: int | None = Field(default=None, ge=1)
    duration_seconds: float | None = Field(default=None, ge=0.25, le=180)
    narration: str | None = Field(default=None, max_length=4000)
    on_screen_text: str | None = Field(default=None, max_length=180)
    visual_description: str | None = Field(default=None, max_length=4000)
    asset_id: uuid.UUID | None = None
    camera_motion: str | None = Field(default=None, max_length=80)
    transition: str | None = Field(default=None, max_length=80)
    config: dict[str, Any] | None = None


class ProductIntakeCreate(BaseModel):
    source_url: HttpUrl


class ProductIntakeConfirm(BaseModel):
    approved_claims: list[str] = Field(default_factory=list)
    disallowed_claims: list[str] = Field(default_factory=list)


class AnalyticsSyncRequest(BaseModel):
    publication_ids: list[uuid.UUID] = Field(default_factory=list)


class ExperimentAnalysisRequest(BaseModel):
    min_views: int = Field(default=1000, ge=1)
    min_observation_hours: int = Field(default=24, ge=0, le=2160)


class ExperimentNextBatchRequest(BaseModel):
    count: int = Field(default=3, ge=1, le=12)
    mutation_axes: list[Literal["hook", "cta", "opening_frame", "asset", "voice", "duration", "format"]] = Field(
        default_factory=lambda: ["hook", "opening_frame", "cta"],
        min_length=1,
    )

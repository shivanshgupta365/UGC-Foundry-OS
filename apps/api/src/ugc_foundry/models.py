import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class RecordMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now_utc, onupdate=now_utc
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ApplicationSetting(RecordMixin, Base):
    __tablename__ = "application_settings"
    key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    value: Mapped[Any] = mapped_column(JSON, default=dict)


class FeatureFlag(RecordMixin, Base):
    __tablename__ = "feature_flags"
    key: Mapped[str] = mapped_column(String(120), unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str] = mapped_column(Text, default="")


class ProviderConfiguration(RecordMixin, Base):
    __tablename__ = "provider_configurations"
    name: Mapped[str] = mapped_column(String(80), unique=True)
    provider_type: Mapped[str] = mapped_column(String(80))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    secret_reference: Mapped[str | None] = mapped_column(String(240), nullable=True)
    base_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    capabilities: Mapped[list[str]] = mapped_column(JSON, default=list)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class ModelConfiguration(RecordMixin, Base):
    __tablename__ = "model_configurations"
    provider_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("provider_configurations.id"))
    capability: Mapped[str] = mapped_column(String(80), index=True)
    model_name: Mapped[str] = mapped_column(String(180))
    routing_mode: Mapped[str] = mapped_column(String(40), default="LOW_COST")
    locality: Mapped[str] = mapped_column(String(20), default="CLOUD")
    estimated_input_cost: Mapped[float] = mapped_column(Float, default=0)
    estimated_output_cost: Mapped[float] = mapped_column(Float, default=0)


class UserProfile(RecordMixin, Base):
    __tablename__ = "user_profiles"
    name: Mapped[str] = mapped_column(String(120), default="Operator")
    preferences: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Brand(RecordMixin, Base):
    __tablename__ = "brands"
    name: Mapped[str] = mapped_column(String(160), unique=True)
    description: Mapped[str] = mapped_column(Text, default="")
    voice: Mapped[list[str]] = mapped_column(JSON, default=list)
    target_countries: Mapped[list[str]] = mapped_column(JSON, default=list)
    vocabulary: Mapped[list[str]] = mapped_column(JSON, default=list)
    banned_phrases: Mapped[list[str]] = mapped_column(JSON, default=list)
    visual_style: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    cta_rules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    compliance_rules: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    audiences: Mapped[list["AudienceSegment"]] = relationship(back_populates="brand")
    products: Mapped[list["Product"]] = relationship(back_populates="brand")


class LibraryRecord(RecordMixin, Base):
    """Normalized home for smaller GTM entities such as pains, proof points and CTAs."""

    __tablename__ = "library_records"
    record_type: Mapped[str] = mapped_column(String(60), index=True)
    brand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brands.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("record_type", "brand_id", "name"),)


class AudienceSegment(RecordMixin, Base):
    __tablename__ = "audience_segments"
    brand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brands.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    demographics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    geography: Mapped[list[str]] = mapped_column(JSON, default=list)
    pains: Mapped[list[str]] = mapped_column(JSON, default=list)
    desired_outcomes: Mapped[list[str]] = mapped_column(JSON, default=list)
    objections: Mapped[list[str]] = mapped_column(JSON, default=list)
    platforms: Mapped[list[str]] = mapped_column(JSON, default=list)
    language_style: Mapped[str] = mapped_column(Text, default="")
    brand: Mapped[Brand] = relationship(back_populates="audiences")


class Product(RecordMixin, Base):
    __tablename__ = "products"
    brand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brands.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    category: Mapped[str] = mapped_column(String(120), default="digital product")
    problem_solved: Mapped[str] = mapped_column(Text, default="")
    features: Mapped[list[str]] = mapped_column(JSON, default=list)
    benefits: Mapped[list[str]] = mapped_column(JSON, default=list)
    differentiators: Mapped[list[str]] = mapped_column(JSON, default=list)
    approved_claims: Mapped[list[str]] = mapped_column(JSON, default=list)
    disallowed_claims: Mapped[list[str]] = mapped_column(JSON, default=list)
    landing_page_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    brand: Mapped[Brand] = relationship(back_populates="products")
    offers: Mapped[list["Offer"]] = relationship(back_populates="product")


class Offer(RecordMixin, Base):
    __tablename__ = "offers"
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    name: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    price: Mapped[float] = mapped_column(Float, default=0)
    currency: Mapped[str] = mapped_column(String(8), default="USD")
    cta: Mapped[str] = mapped_column(String(240), default="Learn more")
    destination_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    product: Mapped[Product] = relationship(back_populates="offers")


class Campaign(RecordMixin, Base):
    __tablename__ = "campaigns"
    brand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brands.id"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    audience_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("audience_segments.id"))
    offer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("offers.id"))
    name: Mapped[str] = mapped_column(String(220))
    goal: Mapped[str] = mapped_column(String(80))
    funnel_stage: Mapped[str] = mapped_column(String(80))
    pain_or_desire: Mapped[str] = mapped_column(Text)
    cta: Mapped[str] = mapped_column(String(240))
    hypothesis: Mapped[str] = mapped_column(Text)
    platforms: Mapped[list[str]] = mapped_column(JSON, default=list)
    formats: Mapped[list[str]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(40), default="ACTIVE")
    projects: Mapped[list["ContentProject"]] = relationship(back_populates="campaign")


class ContentProject(RecordMixin, Base):
    __tablename__ = "content_projects"
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id"), index=True)
    name: Mapped[str] = mapped_column(String(220))
    format: Mapped[str] = mapped_column(String(100))
    platform: Mapped[str] = mapped_column(String(80))
    state: Mapped[str] = mapped_column(String(40), default="DRAFT", index=True)
    content_declaration: Mapped[str] = mapped_column(String(80), default="DEMONSTRATION")
    selected_hook_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    current_script_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    storyboard_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    creator_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0)
    actual_cost: Mapped[float] = mapped_column(Float, default=0)
    campaign: Mapped[Campaign] = relationship(back_populates="projects")
    ideas: Mapped[list["ContentIdea"]] = relationship(back_populates="project")
    hooks: Mapped[list["Hook"]] = relationship(back_populates="project")


class ResearchItem(RecordMixin, Base):
    __tablename__ = "research_items"
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id"), index=True)
    item_type: Mapped[str] = mapped_column(String(40), default="NOTE")
    title: Mapped[str] = mapped_column(String(220))
    content: Mapped[str] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    verification_status: Mapped[str] = mapped_column(String(30), default="UNVERIFIED")
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class ContentIdea(RecordMixin, Base):
    __tablename__ = "content_ideas"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(240))
    angle: Mapped[str] = mapped_column(Text)
    recommended_format: Mapped[str] = mapped_column(String(100))
    evidence_requirement: Mapped[str] = mapped_column(Text, default="")
    scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="PROPOSED")
    project: Mapped[ContentProject] = relationship(back_populates="ideas")


class Hook(RecordMixin, Base):
    __tablename__ = "hooks"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    framework: Mapped[str] = mapped_column(String(80))
    text: Mapped[str] = mapped_column(Text)
    scores: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    favourite: Mapped[bool] = mapped_column(Boolean, default=False)
    selected: Mapped[bool] = mapped_column(Boolean, default=False)
    project: Mapped[ContentProject] = relationship(back_populates="hooks")


class Script(RecordMixin, Base):
    __tablename__ = "scripts"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(220))
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    full_text: Mapped[str] = mapped_column(Text)
    duration_seconds: Mapped[float] = mapped_column(Float, default=30)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    cta: Mapped[str] = mapped_column(String(240))
    tone: Mapped[str] = mapped_column(String(80), default="natural")
    claim_warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    version_number: Mapped[int] = mapped_column(Integer, default=1)


class ScriptVersion(RecordMixin, Base):
    __tablename__ = "script_versions"
    script_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("scripts.id"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    sections: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    full_text: Mapped[str] = mapped_column(Text)
    change_reason: Mapped[str] = mapped_column(String(240), default="generated")


class Storyboard(RecordMixin, Base):
    __tablename__ = "storyboards"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(220))
    duration_seconds: Mapped[float] = mapped_column(Float, default=30)
    version_number: Mapped[int] = mapped_column(Integer, default=1)
    scenes: Mapped[list["StoryboardScene"]] = relationship(
        back_populates="storyboard", order_by="StoryboardScene.scene_number", cascade="all, delete-orphan"
    )


class StoryboardScene(RecordMixin, Base):
    __tablename__ = "storyboard_scenes"
    storyboard_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("storyboards.id"), index=True)
    scene_number: Mapped[int] = mapped_column(Integer)
    duration_seconds: Mapped[float] = mapped_column(Float)
    narration: Mapped[str] = mapped_column(Text, default="")
    on_screen_text: Mapped[str] = mapped_column(Text, default="")
    visual_description: Mapped[str] = mapped_column(Text, default="")
    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    camera_motion: Mapped[str] = mapped_column(String(80), default="push-in")
    transition: Mapped[str] = mapped_column(String(80), default="cut")
    caption_style: Mapped[str] = mapped_column(String(80), default="foundry-bold")
    evidence_source: Mapped[str | None] = mapped_column(String(500), nullable=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    storyboard: Mapped[Storyboard] = relationship(back_populates="scenes")


class CreatorProfile(RecordMixin, Base):
    __tablename__ = "creator_profiles"
    name: Mapped[str] = mapped_column(String(180))
    creator_type: Mapped[str] = mapped_column(String(80), default="SYNTHETIC_CREATOR")
    presentation_style: Mapped[str] = mapped_column(String(120))
    voice: Mapped[str] = mapped_column(String(120), default="coral")
    accent: Mapped[str] = mapped_column(String(80), default="US neutral")
    energy_level: Mapped[str] = mapped_column(String(40), default="confident")
    appearance: Mapped[str] = mapped_column(Text, default="")
    wardrobe: Mapped[str] = mapped_column(Text, default="")
    setting: Mapped[str] = mapped_column(Text, default="")
    disclosure_required: Mapped[bool] = mapped_column(Boolean, default=True)
    permission_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)


class Asset(RecordMixin, Base):
    __tablename__ = "assets"
    brand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brands.id"), nullable=True)
    product_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    asset_type: Mapped[str] = mapped_column(String(60), index=True)
    display_name: Mapped[str] = mapped_column(String(240))
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    content_type: Mapped[str] = mapped_column(String(120))
    file_hash: Mapped[str] = mapped_column(String(64), index=True)
    source: Mapped[str] = mapped_column(String(80), default="UPLOAD")
    license: Mapped[str] = mapped_column(String(120), default="operator-supplied")
    provider: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt: Mapped[str | None] = mapped_column(Text, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    tags: Mapped[list[str]] = mapped_column(JSON, default=list)
    cost: Mapped[float] = mapped_column(Float, default=0)
    reuse_count: Mapped[int] = mapped_column(Integer, default=0)
    model_revision: Mapped[str | None] = mapped_column(String(240), nullable=True)
    generation_seed: Mapped[int | None] = mapped_column(Integer, nullable=True)
    generation_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rights_status: Mapped[str] = mapped_column(String(40), default="REVIEW_REQUIRED", index=True)
    rights_reference: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=False)
    parent_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("assets.id"), nullable=True
    )
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class RenderTemplate(RecordMixin, Base):
    __tablename__ = "render_templates"
    name: Mapped[str] = mapped_column(String(180), unique=True)
    template_type: Mapped[str] = mapped_column(String(40))
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class RenderJob(RecordMixin, Base):
    __tablename__ = "render_jobs"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("render_templates.id"))
    quality: Mapped[str] = mapped_column(String(20), default="PREVIEW")
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    progress: Mapped[float] = mapped_column(Float, default=0)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    idempotency_key: Mapped[str | None] = mapped_column(String(180), unique=True, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    worker_heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class RenderArtifact(RecordMixin, Base):
    __tablename__ = "render_artifacts"
    render_job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("render_jobs.id"), index=True)
    artifact_type: Mapped[str] = mapped_column(String(60))
    storage_key: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(120))
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class QualityCheck(RecordMixin, Base):
    __tablename__ = "quality_checks"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    render_job_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("render_jobs.id"), nullable=True)
    status: Mapped[str] = mapped_column(String(30))
    score: Mapped[float] = mapped_column(Float, default=0)
    issues: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class PlatformVariant(RecordMixin, Base):
    __tablename__ = "platform_variants"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    platform: Mapped[str] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(240), default="")
    caption: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    hashtags: Mapped[list[str]] = mapped_column(JSON, default=list)
    alt_text: Mapped[str] = mapped_column(Text, default="")
    cta: Mapped[str] = mapped_column(String(240), default="")
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class ExportPackage(RecordMixin, Base):
    __tablename__ = "export_packages"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="PREPARING")
    storage_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)


class PublishingRecord(RecordMixin, Base):
    __tablename__ = "publishing_records"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    platform: Mapped[str] = mapped_column(String(60))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class ContentMetric(RecordMixin, Base):
    __tablename__ = "content_metrics"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    platform: Mapped[str] = mapped_column(String(60))
    values: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)
    recorded_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class Experiment(RecordMixin, Base):
    __tablename__ = "experiments"
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id"), index=True)
    name: Mapped[str] = mapped_column(String(220))
    hypothesis: Mapped[str] = mapped_column(Text)
    metric: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(30), default="PLANNED")
    variants: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)


class Recommendation(RecordMixin, Base):
    __tablename__ = "recommendations"
    campaign_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campaigns.id"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content_projects.id"), nullable=True)
    recommendation_type: Mapped[str] = mapped_column(String(80))
    title: Mapped[str] = mapped_column(String(240))
    reasoning: Mapped[str] = mapped_column(Text)
    action: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="OPEN")


class CostEvent(RecordMixin, Base):
    __tablename__ = "cost_events"
    project_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("content_projects.id"), nullable=True)
    campaign_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("campaigns.id"), nullable=True)
    brand_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("brands.id"), nullable=True)
    provider: Mapped[str] = mapped_column(String(100))
    model: Mapped[str] = mapped_column(String(180))
    operation: Mapped[str] = mapped_column(String(100))
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    media_duration: Mapped[float] = mapped_column(Float, default=0)
    image_count: Mapped[int] = mapped_column(Integer, default=0)
    estimated_cost: Mapped[float] = mapped_column(Float, default=0)
    actual_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    locality: Mapped[str] = mapped_column(String(20), default="LOCAL")


class AuditEvent(RecordMixin, Base):
    __tablename__ = "audit_events"
    event_type: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str] = mapped_column(String(100))
    entity_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AutomationRule(RecordMixin, Base):
    __tablename__ = "automation_rules"
    name: Mapped[str] = mapped_column(String(220))
    trigger_type: Mapped[str] = mapped_column(String(100))
    conditions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    actions: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    publish_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AutomationRun(RecordMixin, Base):
    __tablename__ = "automation_runs"
    rule_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("automation_rules.id"), index=True)
    status: Mapped[str] = mapped_column(String(30))
    reasoning: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class PipelineRun(RecordMixin, Base):
    """Durable execution trace for the operator's input-to-output production pipeline."""

    __tablename__ = "pipeline_runs"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    run_type: Mapped[str] = mapped_column(String(40), default="FULL_PIPELINE")
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    current_stage: Mapped[str | None] = mapped_column(String(80), nullable=True)
    progress: Mapped[float] = mapped_column(Float, default=0)
    operator_input: Mapped[str] = mapped_column(Text, default="")
    use_codex: Mapped[bool] = mapped_column(Boolean, default=True)
    quality_target: Mapped[str] = mapped_column(String(40), default="POLISHED")
    render_quality: Mapped[str] = mapped_column(String(20), default="PREVIEW")
    improvement_stages: Mapped[list[str]] = mapped_column(JSON, default=list)
    stages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    outputs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LocalGenerationJob(RecordMixin, Base):
    """Tracks an external local runtime job until its media is imported into Assets."""

    __tablename__ = "local_generation_jobs"
    prompt_id: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    capability: Mapped[str] = mapped_column(String(40), default="VIDEO")
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    provider: Mapped[str] = mapped_column(String(100), default="local-ltx-video")
    model: Mapped[str] = mapped_column(String(180))
    prompt: Mapped[str] = mapped_column(Text)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)


class CodexRun(RecordMixin, Base):
    """Append-only record for an operator-authorized Codex Power Mode task."""

    __tablename__ = "codex_runs"
    task_type: Mapped[str] = mapped_column(String(80), index=True)
    prompt: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    output: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    command_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class UsageEvent(RecordMixin, Base):
    __tablename__ = "usage_events"
    event_name: Mapped[str] = mapped_column(String(100), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    entity_id: Mapped[uuid.UUID | None] = mapped_column(nullable=True)
    properties: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AutomationRecipe(RecordMixin, Base):
    """A recurring, operator-owned content production definition."""

    __tablename__ = "automation_recipes"
    name: Mapped[str] = mapped_column(String(220))
    brand_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("brands.id"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    campaign_objective: Mapped[str] = mapped_column(String(160))
    brief: Mapped[str] = mapped_column(Text, default="")
    platforms: Mapped[list[str]] = mapped_column(JSON, default=list)
    formats: Mapped[list[str]] = mapped_column(JSON, default=list)
    hook_bank: Mapped[list[str]] = mapped_column(JSON, default=list)
    variant_count: Mapped[int] = mapped_column(Integer, default=3)
    variant_dimensions: Mapped[list[str]] = mapped_column(JSON, default=list)
    provider_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    cadence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    timezone: Mapped[str] = mapped_column(String(80), default="UTC")
    approval_mode: Mapped[str] = mapped_column(String(40), default="APPROVAL_REQUIRED")
    budget: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    connected_account_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    state: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AutomationRecipeRun(RecordMixin, Base):
    __tablename__ = "automation_recipe_runs"
    recipe_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("automation_recipes.id"), index=True)
    project_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("content_projects.id"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    trigger_type: Mapped[str] = mapped_column(String(40), default="MANUAL")
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    input_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    output_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    current_stage: Mapped[str | None] = mapped_column(String(80), nullable=True)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PipelineStageRun(RecordMixin, Base):
    __tablename__ = "pipeline_stage_runs"
    recipe_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("automation_recipe_runs.id"), index=True
    )
    stage_key: Mapped[str] = mapped_column(String(80))
    sequence: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(180), unique=True)
    input_hash: Mapped[str] = mapped_column(String(64))
    output_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    output: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    timeout_seconds: Mapped[int] = mapped_column(Integer, default=1800)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("recipe_run_id", "stage_key"),)


class DurableJob(RecordMixin, Base):
    __tablename__ = "durable_jobs"
    queue: Mapped[str] = mapped_column(String(80), default="pipeline", index=True)
    job_type: Mapped[str] = mapped_column(String(100), index=True)
    status: Mapped[str] = mapped_column(String(30), default="QUEUED", index=True)
    idempotency_key: Mapped[str] = mapped_column(String(180), unique=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    priority: Mapped[int] = mapped_column(Integer, default=100)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
    lease_owner: Mapped[str | None] = mapped_column(String(160), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3)
    cancel_requested: Mapped[bool] = mapped_column(Boolean, default=False)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class JobAttempt(RecordMixin, Base):
    __tablename__ = "job_attempts"
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("durable_jobs.id"), index=True)
    attempt_number: Mapped[int] = mapped_column(Integer)
    worker_id: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(30), default="RUNNING")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    telemetry: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    __table_args__ = (UniqueConstraint("job_id", "attempt_number"),)


class StageArtifact(RecordMixin, Base):
    __tablename__ = "stage_artifacts"
    stage_run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("pipeline_stage_runs.id"), index=True)
    artifact_type: Mapped[str] = mapped_column(String(80))
    storage_key: Mapped[str] = mapped_column(String(500))
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class ApprovalRequest(RecordMixin, Base):
    __tablename__ = "approval_requests"
    recipe_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("automation_recipe_runs.id"), nullable=True, index=True
    )
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    approval_type: Mapped[str] = mapped_column(String(80), default="PUBLICATION")
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    requested_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    decision_notes: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class NarrationTrack(RecordMixin, Base):
    __tablename__ = "narration_tracks"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    asset_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("assets.id"), index=True)
    voice_id: Mapped[str] = mapped_column(String(180))
    script_text: Mapped[str] = mapped_column(Text)
    duration_seconds: Mapped[float] = mapped_column(Float, default=0)
    synthetic: Mapped[bool] = mapped_column(Boolean, default=True)
    model_revision: Mapped[str | None] = mapped_column(String(240), nullable=True)


class CaptionTrack(RecordMixin, Base):
    __tablename__ = "caption_tracks"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    narration_track_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("narration_tracks.id"), index=True)
    language: Mapped[str] = mapped_column(String(20), default="en")
    words: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    cues: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    style: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AudioMix(RecordMixin, Base):
    __tablename__ = "audio_mixes"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    narration_track_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("narration_tracks.id"), index=True)
    music_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    sfx_asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    output_asset_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("assets.id"), nullable=True)
    mix_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    loudness_report: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    silence_report: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class SocialAccount(RecordMixin, Base):
    __tablename__ = "social_accounts"
    platform: Mapped[str] = mapped_column(String(40), index=True)
    external_account_id: Mapped[str] = mapped_column(String(240))
    display_name: Mapped[str] = mapped_column(String(240))
    token_reference: Mapped[str] = mapped_column(String(500))
    refresh_token_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scopes: Mapped[list[str]] = mapped_column(JSON, default=list)
    capabilities: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="CONNECTED", index=True)
    __table_args__ = (UniqueConstraint("platform", "external_account_id"),)


class OAuthSession(RecordMixin, Base):
    __tablename__ = "oauth_sessions"
    platform: Mapped[str] = mapped_column(String(40), index=True)
    state: Mapped[str] = mapped_column(String(180), unique=True, index=True)
    code_verifier: Mapped[str | None] = mapped_column(String(300), nullable=True)
    redirect_uri: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class Publication(RecordMixin, Base):
    __tablename__ = "publications"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    social_account_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("social_accounts.id"), nullable=True, index=True
    )
    render_artifact_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("render_artifacts.id"), nullable=True
    )
    approval_request_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("approval_requests.id"), nullable=True
    )
    platform: Mapped[str] = mapped_column(String(40), index=True)
    mode: Mapped[str] = mapped_column(String(40), default="EXPORT_ONLY")
    status: Mapped[str] = mapped_column(String(40), default="PENDING_APPROVAL", index=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    consent_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    external_post_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class PublicMediaGrant(RecordMixin, Base):
    __tablename__ = "public_media_grants"
    publication_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("publications.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    access_count: Mapped[int] = mapped_column(Integer, default=0)
    last_accessed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class PublishReceipt(RecordMixin, Base):
    __tablename__ = "publish_receipts"
    publication_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("publications.id"), index=True)
    attempt_number: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(40))
    provider_reference: Mapped[str | None] = mapped_column(String(500), nullable=True)
    request_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    response_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("publication_id", "attempt_number"),)


class GenerationSnapshot(RecordMixin, Base):
    __tablename__ = "generation_snapshots"
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    hook_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("hooks.id"), nullable=True)
    script_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("scripts.id"), nullable=True)
    template_slug: Mapped[str] = mapped_column(String(160))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("creator_profiles.id"), nullable=True)
    voice_id: Mapped[str | None] = mapped_column(String(180), nullable=True)
    asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    model_settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    platform_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class AnalyticsSnapshot(RecordMixin, Base):
    __tablename__ = "analytics_snapshots"
    publication_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("publications.id"), index=True)
    generation_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("generation_snapshots.id"), nullable=True, index=True
    )
    platform: Mapped[str] = mapped_column(String(40), index=True)
    recorded_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, index=True)
    raw_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    normalized_metrics: Mapped[dict[str, float]] = mapped_column(JSON, default=dict)


class ExperimentVariant(RecordMixin, Base):
    __tablename__ = "experiment_variants"
    experiment_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("experiments.id"), index=True)
    project_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("content_projects.id"), unique=True)
    parent_variant_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("experiment_variants.id"), nullable=True
    )
    generation_snapshot_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("generation_snapshots.id"), nullable=True
    )
    mutation_axis: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mutation_value: Mapped[str | None] = mapped_column(String(500), nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[str] = mapped_column(String(30), default="ACTIVE", index=True)


class ProductIntake(RecordMixin, Base):
    __tablename__ = "product_intakes"
    source_url: Mapped[str] = mapped_column(String(1000))
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    extracted: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    screenshots: Mapped[list[str]] = mapped_column(JSON, default=list)
    discovered_asset_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    approved_claims: Mapped[list[str]] = mapped_column(JSON, default=list)
    disallowed_claims: Mapped[list[str]] = mapped_column(JSON, default=list)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class TalentConsent(RecordMixin, Base):
    __tablename__ = "talent_consents"
    creator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("creator_profiles.id"), index=True)
    status: Mapped[str] = mapped_column(String(30), default="PENDING", index=True)
    scope: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    evidence_reference: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ModelManifest(RecordMixin, Base):
    __tablename__ = "model_manifests"
    capability: Mapped[str] = mapped_column(String(80), index=True)
    model_id: Mapped[str] = mapped_column(String(300))
    revision: Mapped[str] = mapped_column(String(240))
    checksum: Mapped[str] = mapped_column(String(128))
    license: Mapped[str] = mapped_column(String(240))
    source_url: Mapped[str] = mapped_column(String(1000))
    local_path: Mapped[str] = mapped_column(String(1000))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("model_id", "revision"),)

import asyncio
import io
import json
import mimetypes
import uuid
from collections.abc import AsyncGenerator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.inspection import inspect as sqlalchemy_inspect
from sqlalchemy.orm import Session, selectinload

from .analytics import command_centre_metrics, derived_metrics, generate_recommendations
from .automation_pipeline import build_stage_records, execute_pipeline_run
from .codex_power import CodexPower, execute_codex_run
from .config import get_settings
from .database import get_db
from .exports import create_export, export_path
from .local_media import LocalMediaProvider, LocalModelUnavailable
from .models import (
    ApplicationSetting,
    Asset,
    AudienceSegment,
    AutomationRule,
    AutomationRun,
    Brand,
    Campaign,
    CodexRun,
    ContentIdea,
    ContentMetric,
    ContentProject,
    CostEvent,
    CreatorProfile,
    Experiment,
    ExportPackage,
    Hook,
    LibraryRecord,
    LocalGenerationJob,
    Offer,
    PipelineRun,
    PlatformVariant,
    Product,
    ProviderConfiguration,
    QualityCheck,
    Recommendation,
    RenderArtifact,
    RenderJob,
    RenderTemplate,
    ResearchItem,
    Script,
    Storyboard,
)
from .posts import render_post_slides
from .rendering import render_job
from .schemas import (
    AudienceCreate,
    AudienceRead,
    BrandCreate,
    BrandRead,
    CampaignRead,
    CodexPowerRequest,
    HookRead,
    IdeaRead,
    JobReceipt,
    LocalImageRequest,
    LocalSpeechRequest,
    LocalVideoRequest,
    LocalWorkflowRequest,
    MetricsCreate,
    OfferCreate,
    OfferRead,
    PipelineRunCreate,
    PostRenderRequest,
    ProductCreate,
    ProductRead,
    ProjectRead,
    ProviderSecretWrite,
    QuickCreateRequest,
    RenderCreate,
    ResearchCreate,
    ScriptRead,
    ScriptUpdate,
    StatusTransition,
    StoryboardRead,
)
from .secrets import SecretStore
from .storage import LocalFileStorage
from .workflows import (
    compliance_review,
    create_campaign_projects,
    generate_complete_project,
    get_or_404,
    load_storyboard,
    select_hook,
    total_cost,
    transition_project,
    update_script,
)

router = APIRouter(prefix="/api")
settings = get_settings()
storage = LocalFileStorage()


def db_payload(value: Any) -> Any:
    """Convert ORM rows recursively before Pydantic serializes dict[str, Any]."""
    if isinstance(value, dict):
        return {key: db_payload(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [db_payload(item) for item in value]
    if hasattr(value, "__table__"):
        mapper = sqlalchemy_inspect(value).mapper
        return {column.key: getattr(value, column.key) for column in mapper.column_attrs}
    return value


def asset_payload(asset: Asset) -> dict[str, Any]:
    payload = db_payload(asset)
    payload["preview_url"] = f"/api/assets/{asset.id}/preview"
    payload["download_url"] = f"/api/assets/{asset.id}/download"
    return payload


def artifact_payload(artifact: RenderArtifact) -> dict[str, Any]:
    payload = db_payload(artifact)
    payload["preview_url"] = f"/api/render-artifacts/{artifact.id}/preview"
    return payload


def render_payload(db: Session, job: RenderJob) -> dict[str, Any]:
    payload = db_payload(job)
    artifacts = db.scalars(
        select(RenderArtifact).where(RenderArtifact.render_job_id == job.id)
    ).all()
    payload["artifacts"] = [artifact_payload(artifact) for artifact in artifacts]
    return payload


def pipeline_payload(db: Session, run: PipelineRun) -> dict[str, Any]:
    payload = db_payload(run)
    project = db.get(ContentProject, run.project_id)
    payload["project_name"] = project.name if project else "Deleted project"
    return payload


def inline_file(path: Path, media_type: str) -> FileResponse:
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Preview file is missing")
    return FileResponse(
        path,
        media_type=media_type,
        headers={
            "Content-Disposition": "inline",
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff",
        },
    )


def page_response(db: Session, model: type[Any], page: int, page_size: int, *criteria: Any) -> dict[str, Any]:
    query = select(model).where(getattr(model, "deleted_at").is_(None), *criteria)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, Any]:
    db.execute(select(1))
    return {
        "status": "ok",
        "database": "ready",
        "redis": "optional-inline" if settings.inline_jobs else "required",
        "provider_mode": settings.provider_mode,
        "time": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)) -> dict[str, Any]:
    metrics = command_centre_metrics(db)
    latest_projects = db.scalars(
        select(ContentProject).order_by(ContentProject.updated_at.desc()).limit(6)
    ).all()
    open_recommendations = db.scalars(
        select(Recommendation)
        .where(Recommendation.status == "OPEN")
        .order_by(Recommendation.created_at.desc())
        .limit(5)
    ).all()
    failed_renders = db.scalars(
        select(RenderJob).where(RenderJob.status == "FAILED").limit(5)
    ).all()
    spend = db.scalars(select(CostEvent)).all()
    return {
        "metrics": metrics,
        "daily_spend": total_cost(spend),
        "recent_projects": [ProjectRead.model_validate(project) for project in latest_projects],
        "recommendations": db_payload(open_recommendations),
        "failed_renders": db_payload(failed_renders),
        "suggested_actions": [
            "Create one product-led demonstration",
            "Review the campaign backlog",
            "Record metrics for the latest export",
        ],
    }


@router.get("/brands")
def list_brands(
    page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), db: Session = Depends(get_db)
) -> dict[str, Any]:
    result = page_response(db, Brand, page, page_size)
    result["items"] = [BrandRead.model_validate(item) for item in result["items"]]
    return result


@router.post("/brands", response_model=BrandRead, status_code=201)
def create_brand(payload: BrandCreate, db: Session = Depends(get_db)) -> Brand:
    brand = Brand(**payload.model_dump())
    db.add(brand)
    db.commit()
    db.refresh(brand)
    return brand


@router.get("/audiences")
def list_audiences(
    brand_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    criteria = (AudienceSegment.brand_id == brand_id,) if brand_id else ()
    result = page_response(db, AudienceSegment, page, page_size, *criteria)
    result["items"] = [AudienceRead.model_validate(item) for item in result["items"]]
    return result


@router.post("/audiences", response_model=AudienceRead, status_code=201)
def create_audience(payload: AudienceCreate, db: Session = Depends(get_db)) -> AudienceSegment:
    get_or_404(db, Brand, payload.brand_id)
    audience = AudienceSegment(**payload.model_dump())
    db.add(audience)
    db.commit()
    db.refresh(audience)
    return audience


@router.get("/products")
def list_products(
    brand_id: uuid.UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    criteria = (Product.brand_id == brand_id,) if brand_id else ()
    result = page_response(db, Product, page, page_size, *criteria)
    result["items"] = [ProductRead.model_validate(item) for item in result["items"]]
    return result


@router.post("/products", response_model=ProductRead, status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)) -> Product:
    get_or_404(db, Brand, payload.brand_id)
    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.get("/offers")
def list_offers(product_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(Offer).where(Offer.deleted_at.is_(None))
    if product_id:
        query = query.where(Offer.product_id == product_id)
    offers = db.scalars(query).all()
    return {"items": [OfferRead.model_validate(item) for item in offers], "total": len(offers)}


@router.post("/offers", response_model=OfferRead, status_code=201)
def create_offer(payload: OfferCreate, db: Session = Depends(get_db)) -> Offer:
    get_or_404(db, Product, payload.product_id)
    offer = Offer(**payload.model_dump())
    db.add(offer)
    db.commit()
    db.refresh(offer)
    return offer


@router.get("/gtm")
def gtm_brain(brand_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(LibraryRecord).where(LibraryRecord.deleted_at.is_(None))
    if brand_id:
        query = query.where((LibraryRecord.brand_id == brand_id) | (LibraryRecord.brand_id.is_(None)))
    items = db.scalars(query).all()
    grouped: dict[str, list[Any]] = {}
    for item in items:
        grouped.setdefault(item.record_type, []).append(db_payload(item))
    return grouped


@router.get("/campaigns")
def list_campaigns(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(Campaign).where(Campaign.deleted_at.is_(None)).order_by(Campaign.updated_at.desc())).all()
    return {"items": [CampaignRead.model_validate(item) for item in items], "total": len(items)}


@router.post("/campaigns/quick-create", status_code=201)
def quick_create(payload: QuickCreateRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    campaign, projects = create_campaign_projects(db, payload)
    return {
        "campaign": CampaignRead.model_validate(campaign),
        "projects": [ProjectRead.model_validate(project) for project in projects],
    }


@router.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    campaign = get_or_404(db, Campaign, campaign_id)
    projects = db.scalars(select(ContentProject).where(ContentProject.campaign_id == campaign.id)).all()
    experiments = db.scalars(select(Experiment).where(Experiment.campaign_id == campaign.id)).all()
    return {
        "campaign": CampaignRead.model_validate(campaign),
        "projects": [ProjectRead.model_validate(project) for project in projects],
        "experiments": db_payload(experiments),
    }


@router.get("/projects")
def list_projects(
    state: str | None = None,
    campaign_id: uuid.UUID | None = None,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    query = select(ContentProject).where(ContentProject.deleted_at.is_(None))
    if state:
        query = query.where(ContentProject.state == state.upper())
    if campaign_id:
        query = query.where(ContentProject.campaign_id == campaign_id)
    items = db.scalars(query.order_by(ContentProject.updated_at.desc())).all()
    return {"items": [ProjectRead.model_validate(item) for item in items], "total": len(items)}


@router.get("/projects/{project_id}")
def get_project(project_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = get_or_404(db, ContentProject, project_id)
    campaign = get_or_404(db, Campaign, project.campaign_id)
    ideas = db.scalars(select(ContentIdea).where(ContentIdea.project_id == project.id)).all()
    hooks = db.scalars(select(Hook).where(Hook.project_id == project.id)).all()
    script = db.get(Script, project.current_script_id) if project.current_script_id else None
    storyboard = load_storyboard(db, project)
    variants = db.scalars(select(PlatformVariant).where(PlatformVariant.project_id == project.id)).all()
    renders = db.scalars(select(RenderJob).where(RenderJob.project_id == project.id).order_by(RenderJob.created_at.desc())).all()
    checks = db.scalars(select(QualityCheck).where(QualityCheck.project_id == project.id).order_by(QualityCheck.created_at.desc())).all()
    return {
        "project": ProjectRead.model_validate(project),
        "campaign": CampaignRead.model_validate(campaign),
        "ideas": [IdeaRead.model_validate(item) for item in ideas],
        "hooks": [HookRead.model_validate(item) for item in hooks],
        "script": ScriptRead.model_validate(script) if script else None,
        "storyboard": StoryboardRead.model_validate(storyboard) if storyboard else None,
        "platform_variants": db_payload(variants),
        "renders": [render_payload(db, render) for render in renders],
        "quality_checks": db_payload(checks),
    }


@router.post("/projects/{project_id}/generate")
def generate_project(project_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = get_or_404(db, ContentProject, project_id)
    result = generate_complete_project(db, project)
    db.refresh(project)
    return {
        "provider": result.provider,
        "model": result.model,
        "locality": result.locality,
        "paid": result.paid,
        "estimated_cost": result.estimated_cost,
        "project": ProjectRead.model_validate(project),
    }


@router.post("/projects/{project_id}/transition", response_model=ProjectRead)
def project_transition(
    project_id: uuid.UUID, payload: StatusTransition, db: Session = Depends(get_db)
) -> ContentProject:
    project = get_or_404(db, ContentProject, project_id)
    return transition_project(db, project, payload.target_state, payload.reason)


@router.post("/projects/{project_id}/approve")
def approve_project(project_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = get_or_404(db, ContentProject, project_id)
    quality = compliance_review(db, project)
    if quality.status == "BLOCK":
        raise HTTPException(status_code=409, detail={"message": "Compliance review blocked approval", "issues": quality.issues})
    if project.state != "REVIEW":
        raise HTTPException(status_code=409, detail="Project must be in REVIEW before approval")
    transition_project(db, project, "APPROVED", "operator approval")
    return {"project": ProjectRead.model_validate(project), "quality": quality}


@router.get("/ideas")
def list_ideas(project_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(ContentIdea).where(ContentIdea.project_id == project_id)).all()
    return {"items": [IdeaRead.model_validate(item) for item in items], "total": len(items)}


@router.get("/hooks")
def list_hooks(project_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(Hook).where(Hook.project_id == project_id)).all()
    return {"items": [HookRead.model_validate(item) for item in items], "total": len(items)}


@router.post("/projects/{project_id}/hooks/{hook_id}/select", response_model=HookRead)
def choose_hook(project_id: uuid.UUID, hook_id: uuid.UUID, db: Session = Depends(get_db)) -> Hook:
    project = get_or_404(db, ContentProject, project_id)
    return select_hook(db, project, hook_id)


@router.get("/scripts/{script_id}", response_model=ScriptRead)
def get_script(script_id: uuid.UUID, db: Session = Depends(get_db)) -> Script:
    return get_or_404(db, Script, script_id)


@router.put("/projects/{project_id}/script", response_model=ScriptRead)
def edit_script(project_id: uuid.UUID, payload: ScriptUpdate, db: Session = Depends(get_db)) -> Script:
    project = get_or_404(db, ContentProject, project_id)
    return update_script(db, project, payload)


@router.get("/storyboards/{storyboard_id}", response_model=StoryboardRead)
def get_storyboard(storyboard_id: uuid.UUID, db: Session = Depends(get_db)) -> Storyboard:
    storyboard = db.scalar(
        select(Storyboard)
        .where(Storyboard.id == storyboard_id)
        .options(selectinload(Storyboard.scenes))
    )
    if not storyboard:
        raise HTTPException(status_code=404, detail="Storyboard not found")
    return storyboard


@router.get("/research")
def list_research(campaign_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(ResearchItem).where(ResearchItem.campaign_id == campaign_id)).all()
    return {"items": db_payload(items), "total": len(items)}


@router.post("/research", status_code=201, response_model=None)
def add_research(payload: ResearchCreate, db: Session = Depends(get_db)) -> ResearchItem:
    get_or_404(db, Campaign, payload.campaign_id)
    values = payload.model_dump()
    values["source_url"] = str(payload.source_url) if payload.source_url else None
    item = ResearchItem(**values)
    db.add(item)
    db.commit()
    db.refresh(item)
    return db_payload(item)


@router.get("/creators")
def list_creators(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(CreatorProfile).where(CreatorProfile.deleted_at.is_(None))).all()
    return {"items": db_payload(items), "total": len(items)}


ALLOWED_MIME_PREFIXES = ("image/", "video/", "audio/", "text/")
ALLOWED_MIME_EXACT = {"application/pdf", "application/json"}
MAX_UPLOAD_BYTES = 200 * 1024 * 1024


@router.get("/assets")
def list_assets(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(Asset).where(Asset.deleted_at.is_(None)).order_by(Asset.created_at.desc())).all()
    return {"items": [asset_payload(item) for item in items], "total": len(items)}


@router.post("/assets", status_code=201, response_model=None)
def upload_asset(
    file: UploadFile = File(...),
    asset_type: str | None = None,
    source: str = "UPLOAD",
    license: str = "operator-supplied",
    db: Session = Depends(get_db),
) -> Asset:
    content_type = file.content_type or mimetypes.guess_type(file.filename or "")[0] or "application/octet-stream"
    if not content_type.startswith(ALLOWED_MIME_PREFIXES) and content_type not in ALLOWED_MIME_EXACT:
        raise HTTPException(status_code=415, detail="Unsupported asset type")
    if getattr(file, "size", 0) and file.size > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Asset exceeds the 200 MB upload limit")
    inferred_asset_type = (
        "VIDEO" if content_type.startswith("video/") else
        "AUDIO" if content_type.startswith("audio/") else
        "IMAGE" if content_type.startswith("image/") else
        "DOCUMENT"
    )
    suffix = Path(file.filename or "").suffix[:12]
    key, digest = storage.save(file.file, suffix=suffix)
    duplicate = db.scalar(select(Asset).where(Asset.file_hash == digest))
    if duplicate:
        (settings.asset_root / key).unlink(missing_ok=True)
        if asset_type is None:
            duplicate.asset_type = inferred_asset_type
        duplicate.reuse_count += 1
        db.commit()
        return asset_payload(duplicate)
    asset = Asset(
        asset_type=(asset_type or inferred_asset_type).upper(),
        display_name=Path(file.filename or key).name,
        storage_key=key,
        content_type=content_type,
        file_hash=digest,
        source=source.upper(),
        license=license,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset_payload(asset)


@router.get("/assets/{asset_id}/preview")
def preview_asset(asset_id: uuid.UUID, db: Session = Depends(get_db)) -> FileResponse:
    asset = get_or_404(db, Asset, asset_id)
    return inline_file(settings.asset_root / asset.storage_key, asset.content_type)


@router.get("/assets/{asset_id}/download")
def download_asset(asset_id: uuid.UUID, db: Session = Depends(get_db)) -> FileResponse:
    asset = get_or_404(db, Asset, asset_id)
    path = settings.asset_root / asset.storage_key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Asset file is missing")
    return FileResponse(path, media_type=asset.content_type, filename=asset.display_name)


@router.get("/posts/templates")
def post_templates(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(RenderTemplate).where(RenderTemplate.template_type == "POST")).all()
    return {"items": db_payload(items), "total": len(items)}


@router.post("/projects/{project_id}/posts/render", status_code=201)
def render_posts(
    project_id: uuid.UUID,
    payload: PostRenderRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = get_or_404(db, ContentProject, project_id)
    try:
        job = render_post_slides(db, project, payload.template_slug, payload.slide_count)
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    artifacts = db.scalars(
        select(RenderArtifact).where(RenderArtifact.render_job_id == job.id)
    ).all()
    return {"job": render_payload(db, job), "artifacts": [artifact_payload(item) for item in artifacts]}


@router.get("/renders/templates")
def render_templates(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(RenderTemplate).where(RenderTemplate.template_type == "VIDEO")).all()
    return {"items": db_payload(items), "total": len(items)}


@router.post("/projects/{project_id}/renders", response_model=JobReceipt, status_code=202)
def create_render(
    project_id: uuid.UUID,
    payload: RenderCreate,
    background_tasks: BackgroundTasks,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    db: Session = Depends(get_db),
) -> JobReceipt:
    project = get_or_404(db, ContentProject, project_id)
    if project.state not in {"ASSET_PREPARATION", "READY_TO_RENDER", "FAILED", "REVIEW", "APPROVED"}:
        raise HTTPException(status_code=409, detail="Project is not ready to render")
    if idempotency_key:
        existing = db.scalar(select(RenderJob).where(RenderJob.idempotency_key == idempotency_key))
        if existing:
            return JobReceipt(id=existing.id, status=existing.status, progress=existing.progress, stream_url=f"/api/renders/{existing.id}/events")
    template = db.scalar(select(RenderTemplate).where(RenderTemplate.slug == payload.template_slug))
    if not template:
        raise HTTPException(status_code=404, detail="Render template not found")
    job = RenderJob(
        project_id=project.id,
        template_id=template.id,
        quality=payload.quality,
        idempotency_key=idempotency_key,
        config={"template_slug": template.slug, **payload.model_dump()},
    )
    project.state = "READY_TO_RENDER"
    db.add(job)
    db.commit()
    db.refresh(job)
    if settings.inline_jobs:
        background_tasks.add_task(render_job, job.id)
    else:
        from .worker import render_project

        render_project.send(str(job.id))
    return JobReceipt(id=job.id, status=job.status, progress=job.progress, stream_url=f"/api/renders/{job.id}/events")


@router.get("/renders")
def list_renders(project_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(RenderJob)
    if project_id:
        query = query.where(RenderJob.project_id == project_id)
    items = db.scalars(query.order_by(RenderJob.created_at.desc())).all()
    return {"items": [render_payload(db, item) for item in items], "total": len(items)}


@router.get("/renders/{job_id}")
def get_render(job_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = get_or_404(db, RenderJob, job_id)
    artifacts = db.scalars(select(RenderArtifact).where(RenderArtifact.render_job_id == job.id)).all()
    return {"job": render_payload(db, job), "artifacts": [artifact_payload(item) for item in artifacts]}


@router.get("/render-artifacts/{artifact_id}/preview")
def preview_render_artifact(artifact_id: uuid.UUID, db: Session = Depends(get_db)) -> FileResponse:
    artifact = get_or_404(db, RenderArtifact, artifact_id)
    candidate = (settings.render_root / artifact.storage_key).resolve()
    render_root = settings.render_root.resolve()
    if render_root not in candidate.parents:
        raise HTTPException(status_code=400, detail="Invalid render artifact path")
    return inline_file(candidate, artifact.content_type)


@router.post("/renders/{job_id}/cancel", response_model=None)
def cancel_render(job_id: uuid.UUID, db: Session = Depends(get_db)) -> RenderJob:
    job = get_or_404(db, RenderJob, job_id)
    if job.status in {"COMPLETED", "FAILED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail="Render cannot be cancelled in its current state")
    job.status = "CANCELLED"
    db.commit()
    db.refresh(job)
    return db_payload(job)


@router.post("/renders/{job_id}/retry", response_model=JobReceipt, status_code=202)
def retry_render(job_id: uuid.UUID, background_tasks: BackgroundTasks, db: Session = Depends(get_db)) -> JobReceipt:
    job = get_or_404(db, RenderJob, job_id)
    if job.status not in {"FAILED", "RETRYING"}:
        raise HTTPException(status_code=409, detail="Only failed renders can be retried")
    if job.attempt_count >= 2:
        raise HTTPException(status_code=409, detail="Retry limit reached; operator review is required")
    job.status = "RETRYING"
    job.progress = 0
    job.error_code = None
    job.error_message = None
    db.commit()
    if settings.inline_jobs:
        background_tasks.add_task(render_job, job.id)
    else:
        from .worker import render_project

        render_project.send(str(job.id))
    return JobReceipt(id=job.id, status=job.status, progress=job.progress, stream_url=f"/api/renders/{job.id}/events")


@router.get("/renders/{job_id}/events")
async def render_events(job_id: uuid.UUID) -> StreamingResponse:
    async def events() -> AsyncGenerator[str, None]:
        last = None
        for _ in range(1200):
            from .database import SessionLocal

            with SessionLocal() as session:
                job = session.get(RenderJob, job_id)
                if not job:
                    yield f"event: error\ndata: {json.dumps({'detail': 'Render not found'})}\n\n"
                    return
                state = (job.status, job.progress, job.error_message)
                if state != last:
                    yield f"event: progress\ndata: {json.dumps({'id': str(job.id), 'status': job.status, 'progress': job.progress, 'error': job.error_message})}\n\n"
                    last = state
                if job.status in {"COMPLETED", "FAILED", "CANCELLED"}:
                    return
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/renders/{job_id}/download")
def download_render(job_id: uuid.UUID, db: Session = Depends(get_db)) -> FileResponse:
    job = get_or_404(db, RenderJob, job_id)
    artifact = db.scalar(
        select(RenderArtifact).where(
            RenderArtifact.render_job_id == job.id,
            RenderArtifact.artifact_type == "VIDEO",
        )
    )
    if not artifact:
        raise HTTPException(status_code=404, detail="Rendered video is not available")
    return FileResponse(settings.render_root / artifact.storage_key, media_type="video/mp4", filename=f"{job.id}.mp4")


@router.post("/projects/{project_id}/exports", status_code=201, response_model=None)
def build_export(project_id: uuid.UUID, db: Session = Depends(get_db)) -> ExportPackage:
    project = get_or_404(db, ContentProject, project_id)
    return db_payload(create_export(db, project))


@router.get("/exports")
def list_exports(project_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(ExportPackage)
    if project_id:
        query = query.where(ExportPackage.project_id == project_id)
    items = db.scalars(query.order_by(ExportPackage.created_at.desc())).all()
    return {"items": db_payload(items), "total": len(items)}


@router.get("/exports/{package_id}/download")
def download_export(package_id: uuid.UUID, db: Session = Depends(get_db)) -> FileResponse:
    package = get_or_404(db, ExportPackage, package_id)
    return FileResponse(export_path(package), media_type="application/zip", filename=f"ugc-foundry-{package.project_id}.zip")


@router.post("/projects/{project_id}/analytics", status_code=201)
def record_metrics(project_id: uuid.UUID, payload: MetricsCreate, db: Session = Depends(get_db)) -> dict[str, Any]:
    project = get_or_404(db, ContentProject, project_id)
    values = payload.model_dump(exclude={"platform"})
    metric = ContentMetric(project_id=project.id, platform=payload.platform, values=values)
    db.add(metric)
    if project.state in {"EXPORTED", "PUBLISHED"}:
        project.state = "ANALYZED"
    db.commit()
    db.refresh(metric)
    return {"metric": db_payload(metric), "derived": derived_metrics(metric, project)}


@router.get("/analytics")
def analytics(campaign_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    projects_query = select(ContentProject)
    if campaign_id:
        projects_query = projects_query.where(ContentProject.campaign_id == campaign_id)
    projects = db.scalars(projects_query).all()
    rows = []
    for project in projects:
        metric = db.scalar(
            select(ContentMetric).where(ContentMetric.project_id == project.id).order_by(ContentMetric.recorded_for.desc())
        )
        if metric:
            rows.append(
                {
                    "project": ProjectRead.model_validate(project),
                    "metric": db_payload(metric),
                    "derived": derived_metrics(metric, project),
                }
            )
    return {"items": rows, "total": len(rows), "command_centre": command_centre_metrics(db)}


@router.get("/experiments")
def experiments(campaign_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(Experiment)
    if campaign_id:
        query = query.where(Experiment.campaign_id == campaign_id)
    items = db.scalars(query).all()
    return {"items": db_payload(items), "total": len(items)}


@router.post("/campaigns/{campaign_id}/recommendations", status_code=201)
def create_recommendations(campaign_id: uuid.UUID, project_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    campaign = get_or_404(db, Campaign, campaign_id)
    items = generate_recommendations(db, campaign, project_id)
    return {"items": db_payload(items), "total": len(items)}


@router.get("/recommendations")
def recommendations(campaign_id: uuid.UUID | None = None, db: Session = Depends(get_db)) -> dict[str, Any]:
    query = select(Recommendation)
    if campaign_id:
        query = query.where(Recommendation.campaign_id == campaign_id)
    items = db.scalars(query.order_by(Recommendation.created_at.desc())).all()
    return {"items": db_payload(items), "total": len(items)}


@router.get("/automation-studio")
def automation_studio(db: Session = Depends(get_db)) -> dict[str, Any]:
    projects = db.scalars(
        select(ContentProject)
        .where(ContentProject.deleted_at.is_(None))
        .order_by(ContentProject.updated_at.desc())
    ).all()
    runs = db.scalars(select(PipelineRun).order_by(PipelineRun.created_at.desc()).limit(30)).all()
    return {
        "codex": CodexPower().status(),
        "projects": [ProjectRead.model_validate(project) for project in projects],
        "runs": [pipeline_payload(db, run) for run in runs],
        "workflow": {
            "full_pipeline": [
                {"key": key, "label": label}
                for key, label in STUDIO_STAGE_DEFINITIONS.items()
            ],
            "publish_enabled": False,
            "codex_role": "Structured quality worker inside deterministic stages; not a chat surface.",
        },
    }


STUDIO_STAGE_DEFINITIONS = {
    "INTAKE": "Lock campaign input",
    "GENERATE": "Generate strategy, hooks, script and storyboard",
    "STRATEGY": "Codex strategy quality gate",
    "HOOK": "Codex hook quality gate",
    "SCRIPT": "Codex script quality gate",
    "STORYBOARD": "Codex storyboard quality gate",
    "MEDIA": "Codex image/video direction",
    "RENDER": "Codex render direction and real media render",
    "METADATA": "Codex publishing metadata",
    "COMPLIANCE": "Deterministic compliance and approval gate",
    "EXPORT": "Build publishing ZIP",
}


@router.post("/automation-studio/runs", status_code=202)
def create_pipeline_run(
    payload: PipelineRunCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    project = get_or_404(db, ContentProject, payload.project_id)
    if payload.use_codex:
        status = CodexPower().status()
        if not status.get("automation_ready"):
            raise HTTPException(status_code=409, detail=status)
    stages = build_stage_records(payload.run_type, payload.use_codex, payload.improvement_stages)
    if not stages:
        raise HTTPException(status_code=422, detail="The pipeline has no executable stages")
    run = PipelineRun(
        project_id=project.id,
        run_type=payload.run_type,
        status="QUEUED",
        operator_input=payload.operator_input,
        use_codex=payload.use_codex,
        quality_target=payload.quality_target,
        render_quality=payload.render_quality,
        improvement_stages=payload.improvement_stages,
        stages=stages,
        outputs={},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(execute_pipeline_run, run.id)
    return {"id": run.id, "status": run.status, "poll_url": f"/api/automation-studio/runs/{run.id}"}


@router.get("/automation-studio/runs")
def list_pipeline_runs(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(PipelineRun).order_by(PipelineRun.created_at.desc()).limit(100)).all()
    return {"items": [pipeline_payload(db, item) for item in items], "total": len(items)}


@router.get("/automation-studio/runs/{run_id}")
def get_pipeline_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    return pipeline_payload(db, get_or_404(db, PipelineRun, run_id))


@router.post("/automation-studio/runs/{run_id}/cancel")
def cancel_pipeline_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    run = get_or_404(db, PipelineRun, run_id)
    if run.status not in {"QUEUED", "RUNNING"}:
        raise HTTPException(status_code=409, detail="Only active pipelines can be cancelled")
    run.cancel_requested = True
    db.commit()
    return pipeline_payload(db, run)


@router.post("/automation-studio/runs/{run_id}/retry", status_code=202)
def retry_pipeline_run(
    run_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    source = get_or_404(db, PipelineRun, run_id)
    if source.status not in {"FAILED", "CANCELLED"}:
        raise HTTPException(status_code=409, detail="Only failed or cancelled pipelines can be retried")
    run = PipelineRun(
        project_id=source.project_id,
        run_type=source.run_type,
        status="QUEUED",
        operator_input=source.operator_input,
        use_codex=source.use_codex,
        quality_target=source.quality_target,
        render_quality=source.render_quality,
        improvement_stages=source.improvement_stages,
        stages=build_stage_records(source.run_type, source.use_codex, source.improvement_stages),
        outputs={},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(execute_pipeline_run, run.id)
    return {"id": run.id, "status": run.status, "poll_url": f"/api/automation-studio/runs/{run.id}"}


@router.get("/automation-studio/runs/{run_id}/events")
async def pipeline_events(run_id: uuid.UUID) -> StreamingResponse:
    async def events() -> AsyncGenerator[str, None]:
        last = None
        for _ in range(3600):
            from .database import SessionLocal

            with SessionLocal() as session:
                run = session.get(PipelineRun, run_id)
                if not run:
                    yield f"event: error\ndata: {json.dumps({'detail': 'Pipeline not found'})}\n\n"
                    return
                state = (run.status, run.current_stage, run.progress, run.error)
                if state != last:
                    yield f"event: progress\ndata: {json.dumps({'id': str(run.id), 'status': run.status, 'stage': run.current_stage, 'progress': run.progress, 'error': run.error})}\n\n"
                    last = state
                if run.status in {"COMPLETED", "FAILED", "CANCELLED"}:
                    return
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


@router.get("/automation")
def automation_rules(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(AutomationRule).where(AutomationRule.deleted_at.is_(None))).all()
    return {"items": db_payload(items), "total": len(items)}


@router.post("/automation/{rule_id}/run", status_code=202, response_model=None)
def run_automation(rule_id: uuid.UUID, db: Session = Depends(get_db)) -> AutomationRun:
    rule = get_or_404(db, AutomationRule, rule_id)
    if rule.publish_enabled:
        raise HTTPException(status_code=409, detail="Automatic publishing is disabled in this release")
    run = AutomationRun(
        rule_id=rule.id,
        status="COMPLETED",
        reasoning=f"Rule evaluated deterministically: {rule.conditions}",
        result={"actions_recommended": rule.actions, "published": False},
    )
    rule.last_run_at = datetime.now(timezone.utc)
    db.add(run)
    db.commit()
    db.refresh(run)
    return db_payload(run)


@router.get("/settings")
def app_settings(db: Session = Depends(get_db)) -> dict[str, Any]:
    values = db.scalars(select(ApplicationSetting)).all()
    return {
        "items": db_payload(values),
        "runtime": {
            "provider_mode": settings.provider_mode,
            "inline_jobs": settings.inline_jobs,
            "daily_budget_usd": settings.daily_budget_usd,
            "project_budget_usd": settings.project_budget_usd,
            "data_root": str(settings.data_root),
            "codex_power": CodexPower().status(),
        },
    }


@router.get("/local-models")
def local_model_status() -> dict[str, Any]:
    return LocalMediaProvider().readiness()


@router.post("/local-models/image", status_code=201, response_model=None)
def generate_local_image(payload: LocalImageRequest, db: Session = Depends(get_db)) -> Asset:
    output = settings.temp_root / f"local-image-{uuid.uuid4()}.png"
    try:
        LocalMediaProvider().generate_image(
            payload.prompt,
            output,
            width=payload.width,
            height=payload.height,
            seed=payload.seed,
        )
    except LocalModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    with output.open("rb") as source:
        key, digest = storage.save(source, suffix=".png")
    output.unlink(missing_ok=True)
    asset = Asset(
        asset_type="IMAGE",
        display_name=f"local-sdxl-{digest[:8]}.png",
        storage_key=key,
        content_type="image/png",
        file_hash=digest,
        source="GENERATED",
        license="OpenRAIL++ model output; operator review required",
        provider="local-sdxl-turbo",
        prompt=payload.prompt,
        width=payload.width,
        height=payload.height,
        cost=0,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset_payload(asset)


@router.post("/local-models/speech", status_code=201, response_model=None)
def generate_local_speech(payload: LocalSpeechRequest, db: Session = Depends(get_db)) -> Asset:
    output = settings.temp_root / f"piper-{uuid.uuid4()}.wav"
    try:
        LocalMediaProvider().synthesize_speech(payload.text, output)
    except LocalModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    with output.open("rb") as source:
        key, digest = storage.save(source, suffix=".wav")
    output.unlink(missing_ok=True)
    asset = Asset(
        asset_type="NARRATION",
        display_name=f"local-piper-{digest[:8]}.wav",
        storage_key=key,
        content_type="audio/wav",
        file_hash=digest,
        source="GENERATED",
        license="Piper generated voice; disclose synthetic narration",
        provider="local-piper",
        prompt=payload.text,
        cost=0,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset_payload(asset)


@router.post("/local-models/transcribe")
def transcribe_local_audio(file: UploadFile = File(...)) -> dict[str, Any]:
    suffix = Path(file.filename or "audio.wav").suffix[:12]
    source = settings.temp_root / f"transcribe-{uuid.uuid4()}{suffix}"
    with source.open("wb") as destination:
        while chunk := file.file.read(1024 * 1024):
            destination.write(chunk)
    try:
        return LocalMediaProvider().transcribe(source)
    except LocalModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    finally:
        source.unlink(missing_ok=True)


@router.post("/local-models/comfyui/submit", status_code=202)
def submit_local_workflow(payload: LocalWorkflowRequest) -> dict[str, Any]:
    try:
        prompt_id = LocalMediaProvider().submit_comfy_workflow(payload.workflow)
    except LocalModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"prompt_id": prompt_id, "status": "QUEUED", "paid": False, "locality": "LOCAL"}


@router.post("/local-models/video", status_code=202)
def generate_local_video(payload: LocalVideoRequest, db: Session = Depends(get_db)) -> dict[str, Any]:
    provider = LocalMediaProvider()
    if not provider.readiness()["video"]["installed"]:
        raise HTTPException(status_code=503, detail="LTX-Video 2B model files are not installed")
    workflow = provider.default_ltx_workflow(**payload.model_dump())
    try:
        prompt_id = provider.submit_comfy_workflow(workflow)
    except LocalModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    job = LocalGenerationJob(
        prompt_id=prompt_id,
        capability="VIDEO",
        status="QUEUED",
        provider="local-ltx-video",
        model="LTX-Video 2B 0.9.8 distilled FP8",
        prompt=payload.prompt,
        parameters=payload.model_dump(),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return {
        "id": job.id,
        "prompt_id": prompt_id,
        "status": "QUEUED",
        "status_url": f"/api/local-models/video-jobs/{job.id}",
        "paid": False,
        "locality": "LOCAL",
        "model": "LTX-Video 2B 0.9.8 distilled FP8",
        "output": "ComfyUI/output/UGCFoundry/LTX_*.webm",
    }


def _comfy_output_references(value: Any) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if isinstance(value, dict):
        if isinstance(value.get("filename"), str) and value.get("type", "output") in {"output", "temp"}:
            found.append(value)
        for child in value.values():
            found.extend(_comfy_output_references(child))
    elif isinstance(value, list):
        for child in value:
            found.extend(_comfy_output_references(child))
    return found


@router.get("/local-models/video-jobs/{job_id}")
def local_video_job(job_id: uuid.UUID, db: Session = Depends(get_db)) -> dict[str, Any]:
    job = get_or_404(db, LocalGenerationJob, job_id)
    if job.asset_id:
        asset = get_or_404(db, Asset, job.asset_id)
        return {"job": db_payload(job), "asset": asset_payload(asset)}
    provider = LocalMediaProvider()
    try:
        history = provider.comfy_history(job.prompt_id)
    except LocalModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    if history is None:
        if job.status == "QUEUED":
            job.status = "RUNNING"
            db.commit()
        return {"job": db_payload(job), "asset": None}
    status = history.get("status", {})
    if status.get("status_str") == "error" or status.get("completed") is False:
        job.status = "FAILED"
        job.error = "ComfyUI reported a failed local video generation"
        db.commit()
        return {"job": db_payload(job), "asset": None}
    references = [
        reference
        for reference in _comfy_output_references(history.get("outputs", {}))
        if Path(reference["filename"]).suffix.lower() in {".webm", ".mp4", ".mov"}
    ]
    if not references:
        job.status = "RUNNING"
        db.commit()
        return {"job": db_payload(job), "asset": None}
    reference = references[0]
    try:
        content = provider.download_comfy_output(reference)
    except LocalModelUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    suffix = Path(reference["filename"]).suffix.lower()
    key, digest = storage.save(io.BytesIO(content), suffix=suffix)
    duplicate = db.scalar(select(Asset).where(Asset.file_hash == digest))
    if duplicate:
        (settings.asset_root / key).unlink(missing_ok=True)
        duplicate.reuse_count += 1
        asset = duplicate
    else:
        asset = Asset(
            asset_type="VIDEO",
            display_name=f"local-ltx-{digest[:8]}{suffix}",
            storage_key=key,
            content_type=mimetypes.guess_type(reference["filename"])[0] or "video/webm",
            file_hash=digest,
            source="GENERATED",
            license="LTX-Video generated output; operator review required",
            provider=job.provider,
            prompt=job.prompt,
            width=int(job.parameters.get("width", 0)) or None,
            height=int(job.parameters.get("height", 0)) or None,
            duration_seconds=(float(job.parameters.get("frames", 0)) / float(job.parameters.get("fps", 24))) or None,
            tags=[f"comfy-prompt:{job.prompt_id}"],
            cost=0,
        )
        db.add(asset)
        db.flush()
    job.asset_id = asset.id
    job.status = "COMPLETED"
    db.commit()
    db.refresh(asset)
    return {"job": db_payload(job), "asset": asset_payload(asset)}


@router.get("/codex/status")
def codex_status() -> dict[str, Any]:
    return CodexPower().status()


@router.post("/codex/runs", status_code=202)
def create_codex_run(
    payload: CodexPowerRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    status = CodexPower().status()
    if not status.get("enabled") or not status.get("installed") or not status.get("authenticated"):
        raise HTTPException(status_code=409, detail=status)
    run = CodexRun(
        task_type=payload.task_type,
        prompt=payload.prompt,
        status="QUEUED",
        command_metadata={"context": payload.context, "sandbox": "read-only", "operator_authorized": True},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background_tasks.add_task(execute_codex_run, run.id)
    return {"id": run.id, "status": run.status, "poll_url": f"/api/codex/runs/{run.id}"}


@router.get("/codex/runs")
def list_codex_runs(db: Session = Depends(get_db)) -> dict[str, Any]:
    items = db.scalars(select(CodexRun).order_by(CodexRun.created_at.desc()).limit(50)).all()
    return {"items": db_payload(items), "total": len(items)}


@router.get("/codex/runs/{run_id}", response_model=None)
def get_codex_run(run_id: uuid.UUID, db: Session = Depends(get_db)) -> CodexRun:
    return db_payload(get_or_404(db, CodexRun, run_id))


@router.get("/providers")
def providers(db: Session = Depends(get_db)) -> dict[str, Any]:
    secrets = SecretStore()
    items = db.scalars(select(ProviderConfiguration)).all()
    return {
        "items": [
            {
                "id": str(item.id),
                "name": item.name,
                "provider_type": item.provider_type,
                "enabled": item.enabled,
                "configured": bool(secrets.get(item.provider_type)) if item.provider_type in {"openai", "fastrouter"} else True,
                "base_url": item.base_url,
                "capabilities": item.capabilities,
                "config": item.config,
            }
            for item in items
        ]
    }


@router.put("/providers/secret")
def save_provider_secret(payload: ProviderSecretWrite, db: Session = Depends(get_db)) -> dict[str, Any]:
    reference = SecretStore().set(payload.provider, payload.api_key)
    config = db.scalar(select(ProviderConfiguration).where(ProviderConfiguration.provider_type == payload.provider))
    if config:
        config.secret_reference = reference
        config.enabled = True
        db.commit()
    return {"provider": payload.provider, "configured": True, "secret_reference": reference}


@router.post("/providers/fastrouter/models/refresh")
def refresh_fastrouter_models() -> dict[str, Any]:
    api_key = SecretStore().get("fastrouter") or settings.fastrouter_api_key
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        response = httpx.get(f"{settings.fastrouter_base_url}/models", headers=headers, timeout=20)
        response.raise_for_status()
        models = response.json().get("data", [])
        return {"items": models, "total": len(models)}
    except httpx.HTTPError as error:
        raise HTTPException(status_code=502, detail=f"FastRouter model discovery failed: {error}") from error

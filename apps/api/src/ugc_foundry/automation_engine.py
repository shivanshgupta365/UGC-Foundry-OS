import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from .database import SessionLocal
from .durable_jobs import canonical_hash, dispatch_job, enqueue_job
from .exports import create_export
from .media_pipeline import (
    ensure_audio_mix,
    ensure_narration_and_captions,
    ensure_scene_assets,
)
from .models import (
    ApprovalRequest,
    AudienceSegment,
    AutomationRecipe,
    AutomationRecipeRun,
    Campaign,
    ContentProject,
    Experiment,
    ExperimentVariant,
    GenerationSnapshot,
    Hook,
    Offer,
    PipelineStageRun,
    Publication,
    RenderJob,
    RenderTemplate,
    SocialAccount,
    StoryboardScene,
)
from .quality_gates import persist_quality_check, pre_render_quality
from .rendering import render_job
from .workflows import generate_complete_project

RECIPE_STAGES = [
    "INTAKE",
    "CAMPAIGN_PLANNING",
    "VARIANT_PLANNING",
    "SCRIPT",
    "STORYBOARD",
    "SCENE_ASSET_GENERATION",
    "NARRATION",
    "CAPTION_ALIGNMENT",
    "AUDIO_MIX",
    "PRE_RENDER_QUALITY",
    "RENDER",
    "POST_RENDER_QUALITY",
    "HUMAN_APPROVAL",
    "PLATFORM_PACKAGING",
    "PUBLISHING",
    "PROCESSING_STATUS",
    "ANALYTICS_IMPORT",
    "WINNER_ANALYSIS",
    "NEXT_BATCH_GENERATION",
]


def create_recipe_run(
    db: Any,
    recipe: AutomationRecipe,
    *,
    trigger_type: str = "MANUAL",
    scheduled_for: datetime | None = None,
) -> AutomationRecipeRun:
    input_snapshot = {
        "recipe_id": str(recipe.id),
        "brand_id": str(recipe.brand_id),
        "product_id": str(recipe.product_id),
        "platforms": recipe.platforms,
        "formats": recipe.formats,
        "variant_count": recipe.variant_count,
        "variant_dimensions": recipe.variant_dimensions,
        "provider_settings": recipe.provider_settings,
        "approval_mode": recipe.approval_mode,
    }
    run = AutomationRecipeRun(
        recipe_id=recipe.id,
        status="QUEUED",
        trigger_type=trigger_type,
        scheduled_for=scheduled_for,
        input_snapshot=input_snapshot,
        output_snapshot={},
    )
    db.add(run)
    db.flush()
    input_hash = canonical_hash(input_snapshot)
    for sequence, stage_key in enumerate(RECIPE_STAGES):
        db.add(
            PipelineStageRun(
                recipe_run_id=run.id,
                stage_key=stage_key,
                sequence=sequence,
                status="PENDING",
                idempotency_key=f"{run.id}:{stage_key}:{input_hash[:24]}",
                input_hash=input_hash,
                timeout_seconds=3600 if stage_key in {"SCENE_ASSET_GENERATION", "RENDER"} else 1800,
            )
        )
    job = enqueue_job(
        db,
        job_type="AUTOMATION_RECIPE_RUN",
        payload={"recipe_run_id": str(run.id)},
        idempotency_key=f"recipe-run:{run.id}",
    )
    db.commit()
    dispatch_job(db, job)
    return run


def _create_projects(db: Any, recipe: AutomationRecipe, run: AutomationRecipeRun) -> list[ContentProject]:
    audience = db.scalar(
        select(AudienceSegment)
        .where(AudienceSegment.brand_id == recipe.brand_id, AudienceSegment.deleted_at.is_(None))
        .order_by(AudienceSegment.created_at.asc())
    )
    offer = db.scalar(
        select(Offer)
        .where(Offer.product_id == recipe.product_id, Offer.deleted_at.is_(None))
        .order_by(Offer.created_at.asc())
    )
    if not audience or not offer:
        raise RuntimeError("Automation recipe requires at least one audience and offer")
    platforms = recipe.platforms or ["tiktok"]
    formats = recipe.formats or ["vertical-video"]
    campaign = Campaign(
        brand_id=recipe.brand_id,
        product_id=recipe.product_id,
        audience_id=audience.id,
        offer_id=offer.id,
        name=f"{recipe.name} / {run.id.hex[:8]}",
        goal=recipe.campaign_objective,
        funnel_stage="CONVERSION",
        pain_or_desire=recipe.brief or recipe.campaign_objective,
        cta=offer.cta,
        hypothesis=f"Controlled local variants will improve {recipe.campaign_objective}.",
        platforms=platforms,
        formats=formats,
        status="ACTIVE",
    )
    db.add(campaign)
    db.flush()
    experiment = Experiment(
        campaign_id=campaign.id,
        name=f"{recipe.name} controlled variants",
        hypothesis=campaign.hypothesis,
        metric="completion_rate",
        status="RUNNING",
        variants=[],
    )
    db.add(experiment)
    db.flush()
    axes = recipe.variant_dimensions or ["hook", "opening_frame", "cta"]
    defaults = {
        "hook": recipe.hook_bank
        or [
            "Stop rebuilding the same workflow from zero.",
            "The hidden cost is not the task. It is repeating the setup.",
            "I replaced a recurring workflow with one reusable system.",
        ],
        "cta": [offer.cta, "See the workflow in action", "Build your first reusable workflow"],
        "opening_frame": ["creator-confession", "result-first-screen", "problem-montage"],
        "asset": ["product-screen", "creator-broll", "before-after"],
        "voice": ["warm-direct", "energetic-creator", "calm-expert"],
        "duration": ["20-25", "25-35", "35-45"],
        "format": formats,
    }
    projects: list[ContentProject] = []
    variant_rows: list[dict[str, Any]] = []
    for index in range(recipe.variant_count):
        axis = axes[index % len(axes)]
        values = defaults.get(axis, [f"variant-{index + 1}"])
        mutation_value = values[index % len(values)]
        project = ContentProject(
            campaign_id=campaign.id,
            name=f"{recipe.name} / Variant {index + 1} / {axis}",
            format=formats[index % len(formats)],
            platform=platforms[index % len(platforms)],
            state="DRAFT",
            content_declaration="DEMONSTRATION",
        )
        db.add(project)
        db.flush()
        fingerprint = hashlib.sha256(f"{recipe.id}:{run.id}:{axis}:{index}".encode()).hexdigest()
        variant = ExperimentVariant(
            experiment_id=experiment.id,
            project_id=project.id,
            mutation_axis=axis,
            mutation_value=mutation_value,
            fingerprint=fingerprint,
            status="ACTIVE",
        )
        db.add(variant)
        projects.append(project)
        variant_rows.append(
            {
                "project_id": str(project.id),
                "axis": axis,
                "value": mutation_value,
                "fingerprint": fingerprint,
            }
        )
    experiment.variants = variant_rows
    run.output_snapshot = {
        **run.output_snapshot,
        "campaign_id": str(campaign.id),
        "experiment_id": str(experiment.id),
        "project_ids": [str(project.id) for project in projects],
    }
    run.project_id = projects[0].id if projects else None
    db.commit()
    return projects


def _projects(db: Any, run: AutomationRecipeRun) -> list[ContentProject]:
    ids = [uuid.UUID(value) for value in run.output_snapshot.get("project_ids", [])]
    if not ids and run.project_id:
        ids = [run.project_id]
    return list(db.scalars(select(ContentProject).where(ContentProject.id.in_(ids))).all()) if ids else []


def _stage_output(stage_key: str, db: Any, recipe: AutomationRecipe, run: AutomationRecipeRun) -> dict[str, Any]:
    def cancelled() -> bool:
        db.refresh(run)
        return bool(run.cancel_requested)

    projects = _projects(db, run)
    if stage_key == "INTAKE":
        if not projects:
            projects = _create_projects(db, recipe, run)
        return {"project_ids": [str(project.id) for project in projects]}
    if not projects:
        raise RuntimeError("Recipe run has no projects")
    if stage_key == "CAMPAIGN_PLANNING":
        return {"campaign_id": run.output_snapshot["campaign_id"], "objective": recipe.campaign_objective}
    if stage_key == "VARIANT_PLANNING":
        return {"experiment_id": run.output_snapshot["experiment_id"], "count": len(projects), "dimensions": recipe.variant_dimensions}
    if stage_key == "SCRIPT":
        outputs = []
        for project in projects:
            generated = generate_complete_project(db, project)
            outputs.append({"project_id": str(project.id), "provider": generated.provider, "model": generated.model})
        return {"generated": outputs}
    if stage_key == "STORYBOARD":
        return {"storyboard_ids": [str(project.storyboard_id) for project in projects]}
    if stage_key == "SCENE_ASSET_GENERATION":
        return {
            str(project.id): [
                str(asset.id)
                for asset in ensure_scene_assets(db, project, cancel_check=cancelled)
            ]
            for project in projects
        }
    if stage_key in {"NARRATION", "CAPTION_ALIGNMENT"}:
        pairs = {
            str(project.id): ensure_narration_and_captions(
                db,
                project,
                cancel_check=cancelled,
            )
            for project in projects
        }
        key = "narration_track_ids" if stage_key == "NARRATION" else "caption_track_ids"
        index = 0 if stage_key == "NARRATION" else 1
        return {key: [str(pair[index].id) for pair in pairs.values()]}
    if stage_key == "AUDIO_MIX":
        mix_ids = []
        for project in projects:
            narration, _caption = ensure_narration_and_captions(
                db,
                project,
                cancel_check=cancelled,
            )
            mix_ids.append(str(ensure_audio_mix(db, project, narration).id))
        return {"audio_mix_ids": mix_ids}
    if stage_key == "PRE_RENDER_QUALITY":
        results = {}
        for project in projects:
            result = pre_render_quality(db, project)
            persist_quality_check(db, project, result)
            results[str(project.id)] = result
            if result["status"] == "BLOCK":
                raise RuntimeError(f"Pre-render quality blocked project {project.id}")
        db.commit()
        return results
    if stage_key == "RENDER":
        template = db.scalar(
            select(RenderTemplate)
            .where(RenderTemplate.template_type == "VIDEO", RenderTemplate.active.is_(True))
            .order_by(RenderTemplate.created_at.asc())
        )
        if not template:
            raise RuntimeError("No active video render template is configured")
        jobs = []
        for project in projects:
            existing = db.scalar(
                select(RenderJob).where(RenderJob.idempotency_key == f"recipe:{run.id}:render:{project.id}")
            )
            job = existing or RenderJob(
                project_id=project.id,
                template_id=template.id,
                quality="FINAL",
                status="QUEUED",
                idempotency_key=f"recipe:{run.id}:render:{project.id}",
                config={"template_slug": template.slug},
            )
            if not existing:
                db.add(job)
                db.commit()
                db.refresh(job)
            if job.status != "COMPLETED":
                render_job(job.id)
            jobs.append(str(job.id))
        return {"render_job_ids": jobs}
    if stage_key == "POST_RENDER_QUALITY":
        snapshot_ids = []
        for project in projects:
            hook = db.scalar(
                select(Hook).where(Hook.project_id == project.id, Hook.selected.is_(True))
            )
            scenes = db.scalars(
                select(StoryboardScene)
                .where(StoryboardScene.storyboard_id == project.storyboard_id)
                .order_by(StoryboardScene.scene_number)
            ).all()
            asset_ids = [str(scene.asset_id) for scene in scenes if scene.asset_id]
            snapshot_payload = {
                "project_id": str(project.id),
                "hook_id": str(hook.id) if hook else None,
                "script_id": str(project.current_script_id) if project.current_script_id else None,
                "asset_ids": asset_ids,
                "template_slug": "ugc-problem-solution",
                "provider_settings": recipe.provider_settings,
            }
            fingerprint = canonical_hash(snapshot_payload)
            snapshot = db.scalar(
                select(GenerationSnapshot).where(GenerationSnapshot.fingerprint == fingerprint)
            )
            if not snapshot:
                snapshot = GenerationSnapshot(
                    project_id=project.id,
                    fingerprint=fingerprint,
                    hook_id=hook.id if hook else None,
                    script_id=project.current_script_id,
                    template_slug="ugc-problem-solution",
                    voice_id=str(recipe.provider_settings.get("voice", "piper-default")),
                    asset_ids=asset_ids,
                    model_settings=recipe.provider_settings,
                    platform_metadata={"platform": project.platform, "format": project.format},
                )
                db.add(snapshot)
                db.flush()
            variant = db.scalar(
                select(ExperimentVariant).where(ExperimentVariant.project_id == project.id)
            )
            if variant:
                variant.generation_snapshot_id = snapshot.id
            snapshot_ids.append(str(snapshot.id))
        db.commit()
        return {
            "render_job_ids": run.output_snapshot.get("render_job_ids", []),
            "generation_snapshot_ids": snapshot_ids,
        }
    if stage_key == "HUMAN_APPROVAL":
        if recipe.approval_mode != "APPROVAL_REQUIRED":
            return {
                "approval_ids": [],
                "approval_mode": recipe.approval_mode,
                "operator_selected_non_direct_mode": True,
            }
        approvals = db.scalars(
            select(ApprovalRequest).where(ApprovalRequest.recipe_run_id == run.id)
        ).all()
        if not approvals:
            for project in projects:
                db.add(
                    ApprovalRequest(
                        recipe_run_id=run.id,
                        project_id=project.id,
                        approval_type="PUBLICATION",
                        status="PENDING",
                        requested_payload={"platform": project.platform, "mode": recipe.approval_mode},
                    )
                )
            db.commit()
            approvals = db.scalars(
                select(ApprovalRequest).where(ApprovalRequest.recipe_run_id == run.id)
            ).all()
        if any(item.status == "REJECTED" for item in approvals):
            raise RuntimeError("Operator rejected the publication approval")
        if any(item.status != "APPROVED" for item in approvals):
            raise PendingApproval()
        return {"approval_ids": [str(item.id) for item in approvals]}
    if stage_key == "PLATFORM_PACKAGING":
        return {"export_ids": [str(create_export(db, project).id) for project in projects]}
    if stage_key == "PUBLISHING":
        publications = []
        account_ids = [uuid.UUID(value) for value in recipe.connected_account_ids]
        accounts = db.scalars(select(SocialAccount).where(SocialAccount.id.in_(account_ids))).all() if account_ids else []
        account_by_platform = {account.platform.lower(): account for account in accounts}
        for project in projects:
            account = account_by_platform.get(project.platform.lower())
            mode = {
                "EXPORT_ONLY": "EXPORT_ONLY",
                "PLATFORM_DRAFT": "DRAFT",
                "APPROVAL_REQUIRED": "DIRECT",
            }[recipe.approval_mode]
            requires_account = mode != "EXPORT_ONLY"
            publication = Publication(
                project_id=project.id,
                social_account_id=account.id if account and requires_account else None,
                platform=project.platform.lower(),
                mode=mode if account or not requires_account else "EXPORT_ONLY",
                status="QUEUED" if account or not requires_account else "EXPORTED",
                consent_snapshot={
                    "approved": recipe.approval_mode == "APPROVAL_REQUIRED",
                    "recipe_run_id": str(run.id),
                    "approval_mode": recipe.approval_mode,
                },
                metadata_json={},
            )
            db.add(publication)
            db.flush()
            publications.append(publication)
            if account or not requires_account:
                enqueue_job(
                    db,
                    job_type="PUBLISH_CONTENT",
                    payload={"publication_id": str(publication.id)},
                    idempotency_key=f"publish:{publication.id}",
                    queue="publishing",
                )
        db.commit()
        return {"publication_ids": [str(item.id) for item in publications]}
    if stage_key == "PROCESSING_STATUS":
        return {"publication_ids": run.output_snapshot.get("publication_ids", [])}
    if stage_key == "ANALYTICS_IMPORT":
        return {"scheduled": True, "publication_ids": run.output_snapshot.get("publication_ids", [])}
    if stage_key == "WINNER_ANALYSIS":
        return {"status": "WAITING_FOR_SAMPLE_THRESHOLD"}
    if stage_key == "NEXT_BATCH_GENERATION":
        return {"status": "WAITING_FOR_WINNER"}
    raise RuntimeError(f"Unsupported recipe stage {stage_key}")


class PendingApproval(RuntimeError):
    pass


def execute_recipe_run(run_id: uuid.UUID) -> None:
    with SessionLocal() as db:
        run = db.get(AutomationRecipeRun, run_id)
        if not run or run.status in {"COMPLETED", "CANCELLED"}:
            return
        recipe = db.get(AutomationRecipe, run.recipe_id)
        if not recipe:
            raise RuntimeError("Automation recipe no longer exists")
        run.status = "RUNNING"
        run.started_at = run.started_at or datetime.now(timezone.utc)
        db.commit()
        stages = db.scalars(
            select(PipelineStageRun)
            .where(PipelineStageRun.recipe_run_id == run.id)
            .order_by(PipelineStageRun.sequence)
        ).all()
        try:
            for stage in stages:
                if run.cancel_requested:
                    run.status = "CANCELLED"
                    run.completed_at = datetime.now(timezone.utc)
                    db.commit()
                    return
                if stage.status == "COMPLETED":
                    continue
                run.current_stage = stage.stage_key
                stage.status = "RUNNING"
                stage.attempt_count += 1
                stage.started_at = datetime.now(timezone.utc)
                db.commit()
                try:
                    output = _stage_output(stage.stage_key, db, recipe, run)
                except PendingApproval:
                    stage.status = "WAITING_APPROVAL"
                    run.status = "WAITING_APPROVAL"
                    db.commit()
                    return
                stage.output = output
                stage.output_hash = canonical_hash(output)
                stage.status = "COMPLETED"
                stage.completed_at = datetime.now(timezone.utc)
                run.output_snapshot = {**run.output_snapshot, **output}
                db.commit()
            run.status = "COMPLETED"
            run.current_stage = None
            run.completed_at = datetime.now(timezone.utc)
            recipe.last_run_at = datetime.now(timezone.utc)
            recipe.failure_count = 0
            recipe.last_error = None
            db.commit()
        except Exception as error:
            db.rollback()
            run = db.get(AutomationRecipeRun, run_id)
            recipe = db.get(AutomationRecipe, run.recipe_id) if run else None
            stage = db.scalar(
                select(PipelineStageRun).where(
                    PipelineStageRun.recipe_run_id == run_id,
                    PipelineStageRun.stage_key == (run.current_stage if run else ""),
                )
            )
            if stage:
                stage.status = "FAILED"
                stage.error_code = type(error).__name__
                stage.error_message = str(error)[:4000]
            if run:
                run.status = "FAILED"
                run.completed_at = datetime.now(timezone.utc)
            if recipe:
                recipe.failure_count += 1
                recipe.last_error = str(error)[:4000]
                if recipe.failure_count >= 3:
                    recipe.state = "PAUSED_FAILURE"
            db.commit()
            raise


def retry_recipe_stage(db: Any, run: AutomationRecipeRun, stage_key: str) -> None:
    stages = db.scalars(
        select(PipelineStageRun)
        .where(PipelineStageRun.recipe_run_id == run.id)
        .order_by(PipelineStageRun.sequence)
    ).all()
    target = next((stage for stage in stages if stage.stage_key == stage_key), None)
    if not target:
        raise RuntimeError("Pipeline stage not found")
    for stage in stages:
        if stage.sequence >= target.sequence:
            stage.status = "PENDING"
            stage.output = {}
            stage.output_hash = None
            stage.error_code = None
            stage.error_message = None
            stage.completed_at = None
    run.status = "QUEUED"
    run.current_stage = None
    run.completed_at = None
    job = enqueue_job(
        db,
        job_type="AUTOMATION_RECIPE_RUN",
        payload={"recipe_run_id": str(run.id)},
        idempotency_key=f"recipe-run:{run.id}:retry:{stage_key}:{target.attempt_count + 1}",
    )
    db.commit()
    dispatch_job(db, job)

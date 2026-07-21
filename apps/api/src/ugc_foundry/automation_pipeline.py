import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select

from .codex_power import CodexPower
from .database import SessionLocal
from .exports import create_export
from .models import (
    AuditEvent,
    Campaign,
    CodexRun,
    ContentProject,
    Hook,
    PipelineRun,
    PlatformVariant,
    RenderArtifact,
    RenderJob,
    RenderTemplate,
    Script,
    StoryboardScene,
)
from .posts import render_post_slides
from .rendering import render_job
from .schemas import ScriptUpdate
from .workflows import (
    compliance_review,
    generate_complete_project,
    generation_context,
    load_storyboard,
    transition_project,
    update_script,
)

STAGE_LABELS = {
    "INTAKE": "Lock campaign input",
    "GENERATE": "Generate strategy and creative",
    "CODEX_STRATEGY": "Codex strategy quality gate",
    "CODEX_HOOK": "Codex hook quality gate",
    "CODEX_SCRIPT": "Codex script quality gate",
    "CODEX_STORYBOARD": "Codex storyboard quality gate",
    "CODEX_MEDIA": "Codex media direction",
    "CODEX_RENDER": "Codex render direction",
    "CODEX_METADATA": "Codex publishing metadata",
    "RENDER": "Render and validate media",
    "COMPLIANCE": "Compliance and approval gate",
    "EXPORT": "Build publishing package",
}


class PipelineCancelled(RuntimeError):
    pass


def build_stage_records(run_type: str, use_codex: bool, improvement_stages: list[str]) -> list[dict[str, Any]]:
    keys: list[str] = []
    if run_type == "FULL_PIPELINE":
        keys.extend(["INTAKE", "GENERATE"])
    if use_codex:
        keys.extend(f"CODEX_{stage}" for stage in improvement_stages)
    if run_type == "FULL_PIPELINE":
        keys.extend(["RENDER", "COMPLIANCE", "EXPORT"])
    return [
        {
            "key": key,
            "label": STAGE_LABELS[key],
            "status": "PENDING",
            "detail": "Waiting",
            "quality_score": None,
            "output": {},
        }
        for key in keys
    ]


def _set_stage(
    db: Any,
    run: PipelineRun,
    key: str,
    status: str,
    detail: str,
    output: dict[str, Any] | None = None,
    quality_score: float | None = None,
) -> None:
    stages = [dict(stage) for stage in run.stages]
    for stage in stages:
        if stage["key"] == key:
            stage.update(status=status, detail=detail)
            if output is not None:
                stage["output"] = output
            if quality_score is not None:
                stage["quality_score"] = quality_score
            break
    run.stages = stages
    run.current_stage = key
    completed = sum(stage["status"] in {"COMPLETED", "SKIPPED"} for stage in stages)
    run.progress = completed / max(1, len(stages))
    db.commit()


def _ensure_active(db: Any, run: PipelineRun) -> None:
    db.refresh(run)
    if run.cancel_requested:
        raise PipelineCancelled("Pipeline cancelled by operator")


def _codex_context(db: Any, project: ContentProject, stage: str, operator_input: str, quality_target: str) -> dict[str, Any]:
    campaign = db.get(Campaign, project.campaign_id)
    selected_hook = db.get(Hook, project.selected_hook_id) if project.selected_hook_id else None
    script = db.get(Script, project.current_script_id) if project.current_script_id else None
    storyboard = load_storyboard(db, project)
    variants = db.scalars(select(PlatformVariant).where(PlatformVariant.project_id == project.id)).all()
    return {
        "stage": stage,
        "operator_goal": operator_input,
        "quality_target": quality_target,
        "campaign": {
            "goal": campaign.goal if campaign else "",
            "funnel_stage": campaign.funnel_stage if campaign else "",
            "pain_or_desire": campaign.pain_or_desire if campaign else "",
            "cta": campaign.cta if campaign else "",
            "hypothesis": campaign.hypothesis if campaign else "",
        },
        "project": {
            "name": project.name,
            "format": project.format,
            "platform": project.platform,
            "content_declaration": project.content_declaration,
        },
        "selected_hook": selected_hook.text if selected_hook else "",
        "script": {
            "title": script.title if script else "",
            "full_text": script.full_text if script else "",
            "sections": script.sections if script else [],
            "cta": script.cta if script else "",
        },
        "storyboard": [
            {
                "scene_number": scene.scene_number,
                "duration_seconds": scene.duration_seconds,
                "on_screen_text": scene.on_screen_text,
                "visual_description": scene.visual_description,
                "camera_motion": scene.camera_motion,
            }
            for scene in (storyboard.scenes if storyboard else [])
        ],
        "platform_metadata": [
            {
                "platform": item.platform,
                "title": item.title,
                "caption": item.caption,
                "description": item.description,
                "alt_text": item.alt_text,
            }
            for item in variants
        ],
        "rules": generation_context(db, project)["requirements"],
    }


def _apply_codex_result(db: Any, project: ContentProject, stage: str, result: dict[str, Any]) -> None:
    campaign = db.get(Campaign, project.campaign_id)
    if stage == "STRATEGY" and campaign and result.get("improved_hypothesis"):
        campaign.hypothesis = str(result["improved_hypothesis"])

    if stage == "HOOK" and result.get("improved_hook"):
        hook = db.get(Hook, project.selected_hook_id) if project.selected_hook_id else None
        if hook:
            hook.text = str(result["improved_hook"])

    if stage == "SCRIPT" and project.current_script_id and result.get("improved_script"):
        script = db.get(Script, project.current_script_id)
        if script:
            sections = result.get("improved_script_sections") or script.sections
            update_script(
                db,
                project,
                ScriptUpdate(
                    sections=sections,
                    full_text=str(result["improved_script"]),
                    cta=script.cta,
                    tone="Codex-polished creator-native",
                    change_reason="Codex Automation Studio quality gate",
                ),
            )

    if stage == "STORYBOARD" and project.storyboard_id:
        scenes = db.scalars(
            select(StoryboardScene).where(StoryboardScene.storyboard_id == project.storyboard_id)
        ).all()
        by_number = {scene.scene_number: scene for scene in scenes}
        for replacement in result.get("scene_improvements", []):
            scene = by_number.get(int(replacement.get("scene_number", 0)))
            if not scene:
                continue
            for field in ("on_screen_text", "visual_description", "camera_motion"):
                value = replacement.get(field)
                if value:
                    setattr(scene, field, str(value))

    if stage == "METADATA":
        variants = db.scalars(select(PlatformVariant).where(PlatformVariant.project_id == project.id)).all()
        by_platform = {variant.platform.lower(): variant for variant in variants}
        for replacement in result.get("platform_improvements", []):
            variant = by_platform.get(str(replacement.get("platform", "")).lower())
            if not variant:
                continue
            for field in ("title", "caption", "description", "alt_text"):
                value = replacement.get(field)
                if value:
                    setattr(variant, field, str(value))

    db.add(
        AuditEvent(
            event_type="CODEX_WORKFLOW_IMPROVEMENT_APPLIED",
            entity_type="ContentProject",
            entity_id=project.id,
            details={
                "stage": stage,
                "summary": result.get("summary", ""),
                "quality_score": result.get("quality_score"),
                "risks": result.get("risks", []),
            },
        )
    )
    db.commit()


def _run_codex_stage(db: Any, run: PipelineRun, project: ContentProject, stage: str) -> dict[str, Any]:
    context = _codex_context(db, project, stage, run.operator_input, run.quality_target)
    prompt = (
        f"Quality-improve the {stage.lower()} stage for this UGC project. "
        "Return exact safe replacements in the matching fields, keep unrelated replacement fields empty, "
        "and do not invent evidence, results, testimonials, permissions, or customer claims."
    )
    record = CodexRun(
        task_type="WORKFLOW_IMPROVEMENT",
        prompt=prompt,
        status="RUNNING",
        started_at=datetime.now(timezone.utc),
        command_metadata={
            "context": context,
            "pipeline_run_id": str(run.id),
            "stage": stage,
            "sandbox": "read-only",
            "operator_authorized": True,
        },
    )
    db.add(record)
    db.commit()
    try:
        result = CodexPower().run("WORKFLOW_IMPROVEMENT", prompt, context)
        record.output = result
        record.status = "COMPLETED"
        record.completed_at = datetime.now(timezone.utc)
        _apply_codex_result(db, project, stage, result)
        db.commit()
        return result
    except Exception as error:
        record.status = "FAILED"
        record.error = str(error)[:4000]
        record.completed_at = datetime.now(timezone.utc)
        db.commit()
        raise


def _render_project(db: Any, run: PipelineRun, project: ContentProject) -> dict[str, Any]:
    template = db.scalar(select(RenderTemplate).where(RenderTemplate.slug == project.format))
    if not template:
        fallback = "screen-demo" if project.format == "screen-demo" else "ugc-problem-solution"
        template = db.scalar(select(RenderTemplate).where(RenderTemplate.slug == fallback))
    if not template:
        raise RuntimeError("No compatible render template is configured")
    if project.state == "ASSET_PREPARATION":
        transition_project(db, project, "READY_TO_RENDER", "automation pipeline asset gate")
    if template.template_type == "POST":
        job = render_post_slides(db, project, template.slug, 7)
    else:
        storyboard = load_storyboard(db, project)
        job = RenderJob(
            project_id=project.id,
            template_id=template.id,
            quality=run.render_quality,
            config={
                "template_slug": template.slug,
                "duration_seconds": storyboard.duration_seconds if storyboard else 30,
                "codex_render_directives": run.outputs.get("render_directives", []),
            },
        )
        db.add(job)
        db.commit()
        render_job(job.id)
        db.expire_all()
        job = db.get(RenderJob, job.id)
    artifacts = db.scalars(select(RenderArtifact).where(RenderArtifact.render_job_id == job.id)).all()
    previews = [
        {
            "id": str(artifact.id),
            "type": artifact.artifact_type,
            "content_type": artifact.content_type,
            "preview_url": f"/api/render-artifacts/{artifact.id}/preview",
        }
        for artifact in artifacts
    ]
    return {"render_job_id": str(job.id), "status": job.status, "previews": previews}


def execute_pipeline_run(run_id: uuid.UUID) -> None:
    with SessionLocal() as db:
        run = db.get(PipelineRun, run_id)
        if not run:
            return
        run.status = "RUNNING"
        run.started_at = datetime.now(timezone.utc)
        db.commit()
        current_key = ""
        try:
            project = db.get(ContentProject, run.project_id)
            if not project:
                raise RuntimeError("Pipeline project no longer exists")
            for stage in run.stages:
                _ensure_active(db, run)
                current_key = str(stage["key"])
                _set_stage(db, run, current_key, "RUNNING", "Running now")
                output: dict[str, Any]
                score: float | None = None

                if current_key == "INTAKE":
                    context = generation_context(db, project)
                    output = {
                        "campaign_id": context["campaign_id"],
                        "format": context["format"],
                        "platform": context["platform"],
                        "invariant_locked": all(
                            context.get(key)
                            for key in ("brand_id", "audience", "pain_or_desire", "funnel_stage", "cta")
                        ),
                    }
                    score = 100 if output["invariant_locked"] else 0
                elif current_key == "GENERATE":
                    generated = generate_complete_project(db, project)
                    db.refresh(project)
                    output = {
                        "provider": generated.provider,
                        "model": generated.model,
                        "locality": generated.locality,
                        "paid": generated.paid,
                    }
                    score = 82
                elif current_key.startswith("CODEX_"):
                    codex_stage = current_key.removeprefix("CODEX_")
                    result = _run_codex_stage(db, run, project, codex_stage)
                    output = {
                        "summary": result.get("summary", ""),
                        "recommendations": result.get("recommendations", []),
                        "risks": result.get("risks", []),
                        "evidence_required": result.get("evidence_required", []),
                    }
                    if codex_stage == "MEDIA" and result.get("media_prompt"):
                        run.outputs = {**run.outputs, "media_prompt": result["media_prompt"]}
                    if codex_stage == "RENDER" and result.get("render_directives"):
                        run.outputs = {**run.outputs, "render_directives": result["render_directives"]}
                    score = float(result.get("quality_score", 0))
                elif current_key == "RENDER":
                    output = _render_project(db, run, project)
                    run.outputs = {**run.outputs, **output}
                    score = 100 if output["status"] == "COMPLETED" else 0
                elif current_key == "COMPLIANCE":
                    db.expire_all()
                    project = db.get(ContentProject, run.project_id)
                    quality = compliance_review(db, project)
                    output = quality.model_dump()
                    score = quality.score
                    if quality.status == "BLOCK":
                        raise RuntimeError("Compliance blocked the automated approval gate")
                    if project.state != "REVIEW":
                        raise RuntimeError(f"Rendered project reached unexpected state {project.state}")
                    transition_project(db, project, "APPROVED", "automation pipeline compliance gate")
                elif current_key == "EXPORT":
                    package = create_export(db, project)
                    output = {
                        "export_id": str(package.id),
                        "download_url": f"/api/exports/{package.id}/download",
                        "manifest": package.manifest,
                    }
                    run.outputs = {**run.outputs, **output}
                    score = 100
                else:
                    raise RuntimeError(f"Unsupported pipeline stage {current_key}")

                _set_stage(db, run, current_key, "COMPLETED", "Completed", output, score)
            run.status = "COMPLETED"
            run.current_stage = None
            run.progress = 1
            run.completed_at = datetime.now(timezone.utc)
            run.outputs = {**run.outputs, "project_id": str(project.id), "project_url": f"/projects/{project.id}"}
            db.commit()
        except PipelineCancelled as error:
            run.status = "CANCELLED"
            run.error = str(error)
            run.completed_at = datetime.now(timezone.utc)
            db.commit()
        except Exception as error:
            db.rollback()
            run = db.get(PipelineRun, run_id)
            if not run:
                return
            run.status = "FAILED"
            run.error = str(error)[:4000]
            run.completed_at = datetime.now(timezone.utc)
            if current_key:
                _set_stage(db, run, current_key, "FAILED", str(error)[:500])
            db.commit()

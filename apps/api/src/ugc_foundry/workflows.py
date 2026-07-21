import uuid
from collections.abc import Iterable
from typing import Any

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from .models import (
    AudienceSegment,
    AuditEvent,
    Campaign,
    ContentIdea,
    ContentProject,
    CostEvent,
    ExperimentVariant,
    Hook,
    Offer,
    PlatformVariant,
    Product,
    QualityCheck,
    Script,
    ScriptVersion,
    Storyboard,
    StoryboardScene,
)
from .providers import GeneratedBundle, ProviderResult, ProviderRouter
from .schemas import QualityResult, QuickCreateRequest, ScriptUpdate

PROJECT_TRANSITIONS = {
    "DRAFT": {"RESEARCHING", "IDEATING", "CANCELLED", "ARCHIVED"},
    "RESEARCHING": {"IDEATING", "FAILED", "CANCELLED"},
    "IDEATING": {"SCRIPTING", "FAILED", "CANCELLED"},
    "SCRIPTING": {"STORYBOARDING", "FAILED", "CANCELLED"},
    "STORYBOARDING": {"ASSET_PREPARATION", "FAILED", "CANCELLED"},
    "ASSET_PREPARATION": {"READY_TO_RENDER", "FAILED", "CANCELLED"},
    "READY_TO_RENDER": {"RENDERING", "FAILED", "CANCELLED"},
    "RENDERING": {"REVIEW", "FAILED", "CANCELLED"},
    "REVIEW": {"APPROVED", "READY_TO_RENDER", "CANCELLED"},
    "APPROVED": {"EXPORTED", "READY_TO_RENDER", "ARCHIVED"},
    "EXPORTED": {"PUBLISHED", "ANALYZED", "ARCHIVED"},
    "PUBLISHED": {"ANALYZED", "ARCHIVED"},
    "ANALYZED": {"ARCHIVED"},
    "FAILED": {"DRAFT", "READY_TO_RENDER", "CANCELLED", "ARCHIVED"},
    "CANCELLED": {"DRAFT", "ARCHIVED"},
    "ARCHIVED": set(),
}


def get_or_404(db: Session, model: type[Any], entity_id: uuid.UUID) -> Any:
    entity = db.get(model, entity_id)
    if not entity or getattr(entity, "deleted_at", None):
        raise HTTPException(status_code=404, detail=f"{model.__name__} not found")
    return entity


def transition_project(db: Session, project: ContentProject, target: str, reason: str) -> ContentProject:
    target = target.upper()
    if target not in PROJECT_TRANSITIONS.get(project.state, set()):
        raise HTTPException(
            status_code=409,
            detail=f"Project cannot transition from {project.state} to {target}",
        )
    previous = project.state
    project.state = target
    db.add(
        AuditEvent(
            event_type="PROJECT_STATE_TRANSITION",
            entity_type="ContentProject",
            entity_id=project.id,
            details={"from": previous, "to": target, "reason": reason},
        )
    )
    db.commit()
    db.refresh(project)
    return project


def create_campaign_projects(db: Session, payload: QuickCreateRequest) -> tuple[Campaign, list[ContentProject]]:
    product = get_or_404(db, Product, payload.product_id)
    audience = get_or_404(db, AudienceSegment, payload.audience_id)
    offer = get_or_404(db, Offer, payload.offer_id)
    if product.brand_id != payload.brand_id or audience.brand_id != payload.brand_id:
        raise HTTPException(status_code=422, detail="Product and audience must belong to the selected brand")
    if offer.product_id != product.id:
        raise HTTPException(status_code=422, detail="Offer must belong to the selected product")

    campaign = Campaign(
        brand_id=payload.brand_id,
        product_id=product.id,
        audience_id=audience.id,
        offer_id=offer.id,
        name=f"{product.name}: {payload.pain_or_desire}",
        goal=payload.goal,
        funnel_stage=payload.funnel_stage,
        pain_or_desire=payload.pain_or_desire,
        cta=offer.cta,
        hypothesis=(
            f"A {payload.style} {payload.formats[0]} focused on {payload.pain_or_desire.lower()} "
            f"will improve {payload.goal.lower()} for {audience.name}."
        ),
        platforms=payload.platforms,
        formats=payload.formats,
    )
    db.add(campaign)
    db.flush()
    projects = []
    for index, content_format in enumerate(payload.formats):
        project = ContentProject(
            campaign_id=campaign.id,
            name=f"{product.name} - {content_format.replace('-', ' ').title()}",
            format=content_format,
            platform=payload.platforms[index % len(payload.platforms)],
            state="DRAFT",
            content_declaration="DEMONSTRATION",
        )
        db.add(project)
        projects.append(project)
    db.commit()
    for project in projects:
        db.refresh(project)
    return campaign, projects


def generation_context(db: Session, project: ContentProject) -> dict[str, Any]:
    campaign = get_or_404(db, Campaign, project.campaign_id)
    product = get_or_404(db, Product, campaign.product_id)
    audience = get_or_404(db, AudienceSegment, campaign.audience_id)
    offer = get_or_404(db, Offer, campaign.offer_id)
    controlled_variant = db.scalar(
        select(ExperimentVariant).where(ExperimentVariant.project_id == project.id)
    )
    return {
        "campaign_id": str(campaign.id),
        "brand_id": str(campaign.brand_id),
        "product_name": product.name,
        "product_description": product.description,
        "approved_claims": product.approved_claims,
        "disallowed_claims": product.disallowed_claims,
        "audience": audience.name,
        "audience_pains": audience.pains,
        "desired_outcomes": audience.desired_outcomes,
        "pain_or_desire": campaign.pain_or_desire,
        "goal": campaign.goal,
        "funnel_stage": campaign.funnel_stage,
        "cta": offer.cta,
        "platform": project.platform,
        "format": project.format,
        "content_declaration": project.content_declaration,
        "controlled_variant": (
            {
                "axis": controlled_variant.mutation_axis,
                "value": controlled_variant.mutation_value,
                "instruction": "Change only this creative axis; preserve the shared campaign strategy.",
            }
            if controlled_variant
            else None
        ),
        "requirements": {
            "duration_seconds": "25-40",
            "must_be_credible": True,
            "must_not_invent_testimonials": True,
            "synthetic_actor_disclosure": True,
        },
    }


def generate_complete_project(
    db: Session,
    project: ContentProject,
    router: ProviderRouter | None = None,
) -> ProviderResult[GeneratedBundle]:
    router = router or ProviderRouter()
    context = generation_context(db, project)
    result = router.generate_bundle(context)
    bundle = result.output

    db.execute(delete(ContentIdea).where(ContentIdea.project_id == project.id))
    db.execute(delete(Hook).where(Hook.project_id == project.id))
    for idea in bundle.ideas:
        db.add(
            ContentIdea(
                project_id=project.id,
                title=idea.title,
                angle=idea.angle,
                recommended_format=idea.recommended_format,
                evidence_requirement=idea.evidence_requirement,
                scores=idea.scores,
            )
        )
    hooks: list[Hook] = []
    for index, hook_data in enumerate(bundle.hooks):
        hook = Hook(
            project_id=project.id,
            framework=hook_data.framework,
            text=hook_data.text,
            scores=hook_data.scores,
            selected=index == 0,
        )
        db.add(hook)
        hooks.append(hook)
    db.flush()

    sections = [section.model_dump() for section in bundle.script_sections]
    full_text = " ".join(section["text"] for section in sections)
    script = Script(
        project_id=project.id,
        title=bundle.script_title,
        sections=sections,
        full_text=full_text,
        duration_seconds=sum(scene.duration_seconds for scene in bundle.storyboard),
        word_count=len(full_text.split()),
        cta=context["cta"],
        tone="credible creator-native",
        claim_warnings=[],
    )
    db.add(script)
    db.flush()
    db.add(
        ScriptVersion(
            script_id=script.id,
            version_number=1,
            sections=sections,
            full_text=full_text,
            change_reason=f"generated by {result.provider}/{result.model}",
        )
    )

    storyboard = Storyboard(
        project_id=project.id,
        title=bundle.script_title,
        duration_seconds=sum(scene.duration_seconds for scene in bundle.storyboard),
    )
    db.add(storyboard)
    db.flush()
    for scene in bundle.storyboard:
        db.add(
            StoryboardScene(
                storyboard_id=storyboard.id,
                scene_number=scene.scene_number,
                duration_seconds=scene.duration_seconds,
                narration=scene.narration,
                on_screen_text=scene.on_screen_text,
                visual_description=scene.visual_description,
                camera_motion=scene.camera_motion,
                transition=scene.transition,
                caption_style="foundry-bold",
                config={"safe_area": True},
            )
        )

    db.execute(delete(PlatformVariant).where(PlatformVariant.project_id == project.id))
    for platform, metadata in bundle.platform_metadata.items():
        db.add(
            PlatformVariant(
                project_id=project.id,
                platform=platform,
                title=metadata.get("title", bundle.script_title),
                caption=metadata.get("caption", ""),
                description=metadata.get("description", ""),
                hashtags=metadata.get("hashtags", []),
                alt_text=metadata.get("alt_text", ""),
                cta=context["cta"],
                metadata_json=metadata,
            )
        )

    project.selected_hook_id = hooks[0].id
    project.current_script_id = script.id
    project.storyboard_id = storyboard.id
    project.state = "ASSET_PREPARATION"
    project.estimated_cost += result.estimated_cost
    db.add(
        CostEvent(
            project_id=project.id,
            campaign_id=project.campaign_id,
            brand_id=uuid.UUID(context["brand_id"]),
            provider=result.provider,
            model=result.model,
            operation="campaign_bundle",
            estimated_cost=result.estimated_cost,
            latency_ms=result.latency_ms,
            locality=result.locality,
        )
    )
    db.add(
        AuditEvent(
            event_type="PROJECT_CONTENT_GENERATED",
            entity_type="ContentProject",
            entity_id=project.id,
            details={
                "provider": result.provider,
                "model": result.model,
                "prompt_version": result.prompt_version,
                "locality": result.locality,
            },
        )
    )
    db.commit()
    return result


def select_hook(db: Session, project: ContentProject, hook_id: uuid.UUID) -> Hook:
    hooks = db.scalars(select(Hook).where(Hook.project_id == project.id)).all()
    selected = None
    for hook in hooks:
        hook.selected = hook.id == hook_id
        if hook.selected:
            selected = hook
    if selected is None:
        raise HTTPException(status_code=404, detail="Hook not found for project")
    project.selected_hook_id = selected.id
    db.commit()
    db.refresh(selected)
    return selected


def update_script(db: Session, project: ContentProject, payload: ScriptUpdate) -> Script:
    if not project.current_script_id:
        raise HTTPException(status_code=409, detail="Project has no script")
    script = get_or_404(db, Script, project.current_script_id)
    next_version = script.version_number + 1
    db.add(
        ScriptVersion(
            script_id=script.id,
            version_number=next_version,
            sections=payload.sections,
            full_text=payload.full_text,
            change_reason=payload.change_reason,
        )
    )
    script.sections = payload.sections
    script.full_text = payload.full_text
    script.word_count = len(payload.full_text.split())
    script.cta = payload.cta
    script.tone = payload.tone
    script.version_number = next_version
    db.commit()
    db.refresh(script)
    return script


def compliance_review(db: Session, project: ContentProject) -> QualityResult:
    issues: list[dict[str, Any]] = []
    campaign = get_or_404(db, Campaign, project.campaign_id)
    product = get_or_404(db, Product, campaign.product_id)
    script = get_or_404(db, Script, project.current_script_id) if project.current_script_id else None
    text = script.full_text.lower() if script else ""

    for claim in product.disallowed_claims:
        if claim.lower() in text:
            issues.append({"severity": "BLOCK", "code": "DISALLOWED_CLAIM", "message": claim})
    if project.content_declaration == "REAL_TESTIMONIAL":
        issues.append({"severity": "BLOCK", "code": "TESTIMONIAL_EVIDENCE_REQUIRED", "message": "A real testimonial requires linked evidence and creator permission."})
    if project.content_declaration in {"SYNTHETIC_CREATOR", "DEMONSTRATION", "DRAMATIZED_SCENARIO"}:
        issues.append({"severity": "WARN", "code": "DISCLOSURE_REQUIRED", "message": "Include the synthetic or dramatized-content disclosure in the publishing package."})
    if not script:
        issues.append({"severity": "BLOCK", "code": "SCRIPT_REQUIRED", "message": "Generate or upload a script before approval."})

    status = "BLOCK" if any(i["severity"] == "BLOCK" for i in issues) else "WARN" if issues else "PASS"
    score = max(0, 100 - sum(25 if i["severity"] == "BLOCK" else 8 for i in issues))
    check = QualityCheck(project_id=project.id, status=status, score=score, issues=issues)
    db.add(check)
    db.commit()
    return QualityResult(status=status, score=score, issues=issues)


def load_storyboard(db: Session, project: ContentProject) -> Storyboard | None:
    if not project.storyboard_id:
        return None
    return db.scalar(
        select(Storyboard)
        .where(Storyboard.id == project.storyboard_id)
        .options(selectinload(Storyboard.scenes))
    )


def total_cost(events: Iterable[CostEvent]) -> float:
    return round(sum(event.actual_cost if event.actual_cost is not None else event.estimated_cost for event in events), 6)

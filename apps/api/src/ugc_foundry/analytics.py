import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Campaign, ContentMetric, ContentProject, Recommendation


def derived_metrics(metric: ContentMetric, project: ContentProject) -> dict[str, Any]:
    values = metric.values
    views = max(values.get("views", 0), 1)
    engagements = sum(values.get(key, 0) for key in ("likes", "comments", "shares", "saves"))
    revenue = values.get("revenue", 0)
    return {
        "engagement_rate": round((engagements / views) * 100, 2),
        "save_rate": round((values.get("saves", 0) / views) * 100, 2),
        "share_rate": round((values.get("shares", 0) / views) * 100, 2),
        "click_through_rate": round((values.get("link_clicks", 0) / views) * 100, 2),
        "revenue_per_view": round(revenue / views, 4),
        "content_roi": (
            round(((revenue - project.actual_cost) / project.actual_cost) * 100, 2)
            if project.actual_cost > 0
            else None
        ),
        "roi_status": "CALCULATED" if project.actual_cost > 0 else "NEEDS_TRACKED_COST",
    }


def generate_recommendations(
    db: Session,
    campaign: Campaign,
    project_id: uuid.UUID | None = None,
) -> list[Recommendation]:
    project_query = select(ContentProject).where(ContentProject.campaign_id == campaign.id)
    if project_id:
        project_query = project_query.where(ContentProject.id == project_id)
    projects = db.scalars(project_query).all()
    created: list[Recommendation] = []
    for project in projects:
        metrics = db.scalars(
            select(ContentMetric).where(ContentMetric.project_id == project.id)
        ).all()
        if not metrics:
            recommendation = Recommendation(
                campaign_id=campaign.id,
                project_id=project.id,
                recommendation_type="MEASUREMENT",
                title="Collect the first performance baseline",
                reasoning="The project has no recorded metrics, so no winning pattern can be identified yet.",
                action={"type": "RECORD_METRICS", "metrics": ["views", "completion_rate", "saves", "shares", "link_clicks"]},
            )
            db.add(recommendation)
            created.append(recommendation)
            continue
        latest = metrics[-1].values
        completion = latest.get("completion_rate", 0)
        saves = latest.get("saves", 0)
        shares = latest.get("shares", 0)
        clicks = latest.get("link_clicks", 0)
        views = max(latest.get("views", 0), 1)
        if completion >= 55:
            title = "Create five hook-preserving variations"
            reasoning = f"Completion rate is {completion:.1f}%, indicating that the opening and pacing are retaining viewers."
            action = {"type": "GENERATE_VARIATIONS", "count": 5, "preserve": ["hook_framework", "scene_timing"]}
        elif shares / views >= 0.02:
            title = "Allocate the next batch to story-led formats"
            reasoning = "Share rate is strong relative to views, which suggests the narrative is socially transmissible."
            action = {"type": "INCREASE_FORMAT_ALLOCATION", "format": "cinematic-story"}
        elif saves / views >= 0.03:
            title = "Turn the winning lesson into a carousel"
            reasoning = "Save rate indicates durable educational value; a swipeable framework should extend it."
            action = {"type": "CREATE_REPURPOSE", "format": "educational-carousel"}
        elif clicks / views >= 0.01:
            title = "Increase product-led demonstrations"
            reasoning = "Link clicks are strong enough to justify more conversion-oriented product demonstrations."
            action = {"type": "INCREASE_FORMAT_ALLOCATION", "format": "ugc-product-demo"}
        else:
            title = "Replace the opening hook before changing the offer"
            reasoning = "Retention and action signals are below the initial rule thresholds; test a clearer, more specific opening."
            action = {"type": "REGENERATE_HOOKS", "frameworks": ["result-first", "warning", "demonstration"]}
        recommendation = Recommendation(
            campaign_id=campaign.id,
            project_id=project.id,
            recommendation_type="CONTENT_ALLOCATION",
            title=title,
            reasoning=reasoning,
            action=action,
        )
        db.add(recommendation)
        created.append(recommendation)
    db.commit()
    for item in created:
        db.refresh(item)
    return created


def command_centre_metrics(db: Session) -> dict[str, Any]:
    projects = db.scalars(select(ContentProject)).all()
    metrics = db.scalars(select(ContentMetric)).all()
    recommendations = db.scalars(
        select(Recommendation).where(Recommendation.status == "OPEN")
    ).all()
    return {
        "projects": len(projects),
        "content_backlog": sum(project.state in {"DRAFT", "RESEARCHING", "IDEATING", "SCRIPTING", "STORYBOARDING", "ASSET_PREPARATION"} for project in projects),
        "pending_approvals": sum(project.state == "REVIEW" for project in projects),
        "active_renders": sum(project.state == "RENDERING" for project in projects),
        "exported": sum(project.state in {"EXPORTED", "PUBLISHED", "ANALYZED"} for project in projects),
        "recorded_metrics": len(metrics),
        "gtm_opportunities": len(recommendations),
    }

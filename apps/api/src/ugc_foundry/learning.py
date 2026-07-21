import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select

from .database import SessionLocal
from .models import (
    AnalyticsSnapshot,
    ContentProject,
    Experiment,
    ExperimentVariant,
    Publication,
)
from .workflows import generate_complete_project

CONTROLLED_MUTATIONS: dict[str, list[str]] = {
    "hook": [
        "Open with a specific surprising result, then reveal the mechanism.",
        "Open with a direct problem callout framed as a creator confession.",
        "Open with a contrarian claim that can be proven by the approved product facts.",
    ],
    "opening_frame": ["result-first-screen", "creator-confession", "problem-montage"],
    "cta": [
        "Invite the viewer to see the workflow in action.",
        "Invite the viewer to try the smallest useful first step.",
        "Invite the viewer to save the post and compare the result.",
    ],
    "asset": ["product-screen", "creator-broll", "before-after"],
    "voice": ["warm-direct", "energetic-creator", "calm-expert"],
    "duration": ["20-25 seconds", "25-35 seconds", "35-45 seconds"],
    "format": ["ugc-problem-solution", "screen-demo", "slideshow-listicle"],
}


def next_mutation_value(axis: str, index: int, winner_value: str) -> str:
    candidates = CONTROLLED_MUTATIONS.get(axis, [f"Test a distinct {axis} treatment"])
    alternatives = [candidate for candidate in candidates if candidate != winner_value]
    return alternatives[index % len(alternatives or candidates)]


def _score(metrics: dict[str, float]) -> float:
    views = max(1.0, float(metrics.get("views", 0)))
    completion = float(metrics.get("completion_rate", metrics.get("completion", 0)))
    watch = float(metrics.get("avg_watch_time", 0))
    engagement = sum(float(metrics.get(key, 0)) for key in ("likes", "comments", "shares", "saves")) / views
    return completion * 0.55 + min(watch / 60, 1) * 0.25 + min(engagement, 1) * 0.20


def analyze_experiment(
    experiment_id: uuid.UUID,
    *,
    min_views: int = 1000,
    min_observation_hours: int = 24,
) -> dict[str, Any]:
    with SessionLocal() as db:
        experiment = db.get(Experiment, experiment_id)
        if not experiment:
            raise RuntimeError("Experiment not found")
        variants = db.scalars(
            select(ExperimentVariant).where(ExperimentVariant.experiment_id == experiment.id)
        ).all()
        cutoff = datetime.now(timezone.utc) - timedelta(hours=max(0, min_observation_hours))
        qualified: dict[str, list[tuple[ExperimentVariant, float, dict[str, float]]]] = {}
        for variant in variants:
            project = db.get(ContentProject, variant.project_id)
            if not project or not variant.generation_snapshot_id:
                continue
            publication = db.scalar(
                select(Publication)
                .where(
                    Publication.project_id == project.id,
                    Publication.status == "PUBLISHED",
                    Publication.created_at <= cutoff,
                )
                .order_by(Publication.created_at.desc())
            )
            if not publication:
                continue
            snapshot = db.scalar(
                select(AnalyticsSnapshot)
                .where(
                    AnalyticsSnapshot.publication_id == publication.id,
                    AnalyticsSnapshot.generation_snapshot_id == variant.generation_snapshot_id,
                )
                .order_by(AnalyticsSnapshot.recorded_for.desc())
            )
            if not snapshot or float(snapshot.normalized_metrics.get("views", 0)) < min_views:
                continue
            qualified.setdefault(project.platform, []).append(
                (variant, _score(snapshot.normalized_metrics), snapshot.normalized_metrics)
            )

        winners: list[dict[str, Any]] = []
        for platform, candidates in qualified.items():
            if len(candidates) < 2:
                continue
            candidates.sort(key=lambda item: item[1], reverse=True)
            winner, score, metrics = candidates[0]
            winner.status = "WINNER"
            for candidate, _, _ in candidates[1:]:
                candidate.status = "LOSER"
            winners.append(
                {
                    "platform": platform,
                    "variant_id": str(winner.id),
                    "project_id": str(winner.project_id),
                    "score": score,
                    "metrics": metrics,
                }
            )
        if winners:
            experiment.status = "WINNER_DECLARED"
        db.commit()
        queued_next_batches: list[str] = []
        if winners:
            from .durable_jobs import enqueue_job

            for winner_result in winners:
                winner_variant_id = winner_result["variant_id"]
                job = enqueue_job(
                    db,
                    job_type="NEXT_BATCH",
                    payload={
                        "experiment_id": str(experiment.id),
                        "platform": winner_result["platform"],
                        "count": 3,
                        "mutation_axes": ["hook", "opening_frame", "cta"],
                    },
                    idempotency_key=f"next-batch:{experiment.id}:{winner_variant_id}",
                    queue="generation",
                )
                queued_next_batches.append(str(job.id))
            db.commit()
        return {
            "experiment_id": str(experiment.id),
            "status": experiment.status,
            "qualified_platforms": list(qualified),
            "winners": winners,
            "queued_next_batch_job_ids": queued_next_batches,
            "thresholds": {"min_views": min_views, "min_observation_hours": min_observation_hours},
        }


def generate_next_batch(
    experiment_id: uuid.UUID,
    *,
    count: int = 3,
    mutation_axes: list[str] | None = None,
    platform: str | None = None,
) -> dict[str, Any]:
    axes = mutation_axes or ["hook", "opening_frame", "cta"]
    with SessionLocal() as db:
        experiment = db.get(Experiment, experiment_id)
        if not experiment:
            raise RuntimeError("Experiment not found")
        winners = db.scalars(
            select(ExperimentVariant).where(
                ExperimentVariant.experiment_id == experiment.id,
                ExperimentVariant.status == "WINNER",
            )
        ).all()
        winner = None
        for candidate in winners:
            candidate_project = db.get(ContentProject, candidate.project_id)
            if candidate_project and (not platform or candidate_project.platform == platform):
                winner = candidate
                break
        if not winner:
            raise RuntimeError("A threshold-qualified winner is required before generating the next batch")
        parent = db.get(ContentProject, winner.project_id)
        if not parent:
            raise RuntimeError("Winner project is missing")
        children: list[ContentProject] = []
        for index in range(max(1, min(count, 12))):
            axis = axes[index % len(axes)]
            value = next_mutation_value(axis, index, winner.mutation_value)
            fingerprint = hashlib.sha256(f"{winner.fingerprint}:{axis}:{value}".encode()).hexdigest()
            existing = db.scalar(
                select(ExperimentVariant).where(ExperimentVariant.fingerprint == fingerprint)
            )
            if existing:
                continue
            project = ContentProject(
                campaign_id=parent.campaign_id,
                name=f"{parent.name} / Next {axis} {index + 1}",
                format=parent.format,
                platform=parent.platform,
                state="DRAFT",
                content_declaration=parent.content_declaration,
            )
            db.add(project)
            db.flush()
            db.add(
                ExperimentVariant(
                    experiment_id=experiment.id,
                    project_id=project.id,
                    parent_variant_id=winner.id,
                    mutation_axis=axis,
                    mutation_value=value,
                    fingerprint=fingerprint,
                    status="ACTIVE",
                )
            )
            children.append(project)
        db.commit()
        generated = []
        for project in children:
            result = generate_complete_project(db, project)
            generated.append(
                {
                    "project_id": str(project.id),
                    "provider": result.provider,
                    "model": result.model,
                }
            )
        return {
            "experiment_id": str(experiment.id),
            "parent_variant_id": str(winner.id),
            "platform": parent.platform,
            "generated": generated,
        }

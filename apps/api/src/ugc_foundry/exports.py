import json
import os
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import (
    Campaign,
    ContentProject,
    CostEvent,
    ExportPackage,
    PlatformVariant,
    Product,
    Recommendation,
    RenderArtifact,
    RenderJob,
)
from .workflows import total_cost


def create_export(db: Session, project: ContentProject) -> ExportPackage:
    settings = get_settings()
    if project.state not in {"APPROVED", "EXPORTED", "PUBLISHED", "ANALYZED"}:
        raise HTTPException(status_code=409, detail="Approve the project before exporting")
    package = ExportPackage(project_id=project.id, status="PREPARING", manifest={})
    db.add(package)
    db.flush()
    try:
        campaign = db.get(Campaign, project.campaign_id)
        product = db.get(Product, campaign.product_id)
        variants = db.scalars(
            select(PlatformVariant).where(PlatformVariant.project_id == project.id)
        ).all()
        render_jobs = db.scalars(
            select(RenderJob).where(
                RenderJob.project_id == project.id,
                RenderJob.status == "COMPLETED",
            )
        ).all()
        artifacts = []
        for render in render_jobs:
            artifacts.extend(
                db.scalars(
                    select(RenderArtifact).where(RenderArtifact.render_job_id == render.id)
                ).all()
            )
        costs = db.scalars(select(CostEvent).where(CostEvent.project_id == project.id)).all()
        recommendations = db.scalars(
            select(Recommendation).where(Recommendation.project_id == project.id)
        ).all()

        manifest: dict[str, Any] = {
            "package_id": str(package.id),
            "project_id": str(project.id),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "platforms": campaign.platforms,
            "project_summary": {
                "name": project.name,
                "product": product.name,
                "goal": campaign.goal,
                "audience_id": str(campaign.audience_id),
                "cta": campaign.cta,
                "hypothesis": campaign.hypothesis,
                "content_declaration": project.content_declaration,
            },
            "platform_metadata": {
                variant.platform: {
                    "title": variant.title,
                    "caption": variant.caption,
                    "description": variant.description,
                    "hashtags": variant.hashtags,
                    "alt_text": variant.alt_text,
                    "cta": variant.cta,
                }
                for variant in variants
            },
            "cost_report": {
                "currency": "USD",
                "total": total_cost(costs),
                "events": [
                    {
                        "provider": event.provider,
                        "model": event.model,
                        "operation": event.operation,
                        "cost": event.actual_cost if event.actual_cost is not None else event.estimated_cost,
                        "locality": event.locality,
                    }
                    for event in costs
                ],
            },
            "recommendations": [
                {"title": item.title, "reasoning": item.reasoning, "action": item.action}
                for item in recommendations
            ],
            "files": [
                {
                    "type": artifact.artifact_type,
                    "name": artifact.storage_key,
                    "content_type": artifact.content_type,
                    "metadata": artifact.metadata_json,
                }
                for artifact in artifacts
            ],
        }
        temporary = settings.temp_root / f"{package.id}.zip.part"
        destination = settings.export_root / f"{package.id}.zip"
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("metadata.json", json.dumps(manifest, indent=2))
            archive.writestr("project-summary.json", json.dumps(manifest["project_summary"], indent=2))
            archive.writestr("cost-report.json", json.dumps(manifest["cost_report"], indent=2))
            for platform, metadata in manifest["platform_metadata"].items():
                archive.writestr(
                    f"platforms/{platform.lower().replace(' ', '-')}.json",
                    json.dumps(metadata, indent=2),
                )
            for artifact in artifacts:
                source = settings.render_root / artifact.storage_key
                if source.is_file():
                    archive.write(source, arcname=f"media/{source.name}")
        os.replace(temporary, destination)
        package.status = "COMPLETED"
        package.storage_key = destination.name
        package.manifest = manifest
        project.state = "EXPORTED"
        db.commit()
        db.refresh(package)
        return package
    except Exception as error:
        package.status = "FAILED"
        package.error_message = str(error)
        db.commit()
        raise


def export_path(package: ExportPackage) -> Path:
    if package.status != "COMPLETED" or not package.storage_key:
        raise HTTPException(status_code=409, detail="Export package is not ready")
    path = get_settings().export_root / package.storage_key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Export file is missing")
    return path

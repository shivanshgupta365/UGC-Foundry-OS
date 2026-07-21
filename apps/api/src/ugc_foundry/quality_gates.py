import json
import re
import subprocess
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .media_pipeline import asset_path
from .models import (
    Asset,
    AudioMix,
    Campaign,
    CaptionTrack,
    ContentProject,
    CreatorProfile,
    Product,
    QualityCheck,
    Script,
    StoryboardScene,
)


def _result(issues: list[dict[str, Any]], checks: int) -> dict[str, Any]:
    blockers = [issue for issue in issues if issue["severity"] == "BLOCK"]
    warnings = [issue for issue in issues if issue["severity"] == "WARN"]
    status = "BLOCK" if blockers else "WARN" if warnings else "PASS"
    passed = max(0, checks - len(issues))
    return {"status": status, "score": round(passed / max(1, checks) * 100, 2), "issues": issues}


def pre_render_quality(db: Session, project: ContentProject) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    checks = 10
    if not project.current_script_id or not project.storyboard_id:
        issues.append({"severity": "BLOCK", "code": "PROJECT_INCOMPLETE", "message": "Script and storyboard are required"})
        return _result(issues, checks)
    script = db.get(Script, project.current_script_id)
    scenes = db.scalars(
        select(StoryboardScene)
        .where(StoryboardScene.storyboard_id == project.storyboard_id)
        .order_by(StoryboardScene.scene_number)
    ).all()
    if not scenes:
        issues.append({"severity": "BLOCK", "code": "SCENES_MISSING", "message": "Storyboard has no scenes"})
    for scene in scenes:
        asset = db.get(Asset, scene.asset_id) if scene.asset_id else None
        if not asset:
            issues.append({"severity": "BLOCK", "code": "SCENE_ASSET_MISSING", "message": f"Scene {scene.scene_number} has no asset", "scene": scene.scene_number})
            continue
        try:
            asset_path(asset)
        except RuntimeError:
            issues.append({"severity": "BLOCK", "code": "ASSET_FILE_MISSING", "message": f"Scene {scene.scene_number} asset file is missing", "scene": scene.scene_number})
        if asset.rights_status != "APPROVED":
            issues.append({"severity": "BLOCK", "code": "ASSET_RIGHTS", "message": f"Scene {scene.scene_number} asset rights are not approved", "scene": scene.scene_number})
        if len(scene.on_screen_text) > 90:
            issues.append({"severity": "BLOCK", "code": "TEXT_OVERFLOW", "message": f"Scene {scene.scene_number} text exceeds the safe template limit", "scene": scene.scene_number})
    captions = db.scalar(
        select(CaptionTrack).where(CaptionTrack.project_id == project.id).order_by(CaptionTrack.created_at.desc())
    )
    if not captions or not captions.words or not captions.cues:
        issues.append({"severity": "BLOCK", "code": "CAPTIONS_MISSING", "message": "Word-aligned captions are required"})
    mix = db.scalar(select(AudioMix).where(AudioMix.project_id == project.id).order_by(AudioMix.created_at.desc()))
    if not mix or not mix.output_asset_id:
        issues.append({"severity": "BLOCK", "code": "NARRATION_MISSING", "message": "Narration audio mix is required"})
    elif mix.silence_report.get("detected_segments", 0) > 5:
        issues.append({"severity": "WARN", "code": "EXCESSIVE_SILENCE", "message": "Narration contains several silence segments"})
    campaign = db.get(Campaign, project.campaign_id)
    product = db.get(Product, campaign.product_id) if campaign else None
    script_text = script.full_text.lower() if script else ""
    if product:
        for claim in product.disallowed_claims:
            if claim.lower() in script_text:
                issues.append({"severity": "BLOCK", "code": "DISALLOWED_CLAIM", "message": f"Disallowed claim used: {claim}"})
        numeric_claims = re.findall(r"\b\d+(?:\.\d+)?%?\b", script_text)
        approved = " ".join(product.approved_claims).lower()
        for claim in numeric_claims:
            if claim not in approved:
                issues.append({"severity": "WARN", "code": "UNVERIFIED_NUMERIC_CLAIM", "message": f"Verify numeric claim: {claim}"})
    creator = db.get(CreatorProfile, project.creator_id) if project.creator_id else None
    if creator and creator.disclosure_required and project.content_declaration == "REAL_TESTIMONIAL":
        issues.append({"severity": "BLOCK", "code": "SYNTHETIC_DISCLOSURE", "message": "Synthetic creator cannot be published as a real testimonial"})
    return _result(issues, checks)


def _detect_video_defects(path: Path) -> dict[str, Any]:
    process = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(path),
            "-vf",
            "blackdetect=d=0.5:pix_th=0.10,freezedetect=n=-50dB:d=1.5",
            "-af",
            "silencedetect=noise=-42dB:d=0.7,astats=metadata=1:reset=1",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
    )
    stderr = process.stderr
    return {
        "black_segments": len(re.findall(r"black_start:", stderr)),
        "freeze_segments": len(re.findall(r"freeze_start:", stderr)),
        "silence_segments": len(re.findall(r"silence_start:", stderr)),
        "clipping_detected": "Peak level dB: 0.000000" in stderr,
    }


def post_render_quality(
    path: Path,
    *,
    expected_width: int,
    expected_height: int,
    expected_duration: float,
) -> dict[str, Any]:
    from .rendering import inspect_media

    issues: list[dict[str, Any]] = []
    checks = 9
    metadata = inspect_media(path)
    if metadata["width"] != expected_width or metadata["height"] != expected_height:
        issues.append({"severity": "BLOCK", "code": "DIMENSIONS", "message": "Output dimensions do not match the platform variant"})
    if abs(float(metadata["duration"]) - expected_duration) > max(0.5, expected_duration * 0.03):
        issues.append({"severity": "BLOCK", "code": "DURATION", "message": "Output duration differs from the storyboard"})
    if metadata["video_codec"] != "h264":
        issues.append({"severity": "BLOCK", "code": "VIDEO_CODEC", "message": "H.264 video is required"})
    if metadata["audio_codec"] != "aac":
        issues.append({"severity": "BLOCK", "code": "AUDIO_CODEC", "message": "AAC narration audio is required"})
    defects = _detect_video_defects(path)
    if defects["black_segments"]:
        issues.append({"severity": "BLOCK", "code": "BLACK_FRAMES", "message": "Black frame segments detected", "evidence": defects})
    if defects["freeze_segments"]:
        issues.append({"severity": "BLOCK", "code": "FROZEN_FRAMES", "message": "Frozen frame segments detected", "evidence": defects})
    if defects["silence_segments"] > 5:
        issues.append({"severity": "BLOCK", "code": "SILENT_NARRATION", "message": "Excessive silence detected in final audio", "evidence": defects})
    if defects["clipping_detected"]:
        issues.append({"severity": "WARN", "code": "AUDIO_CLIPPING", "message": "Audio may be clipping", "evidence": defects})
    result = _result(issues, checks)
    result["evidence"] = {"media": metadata, "defects": defects, "tool": "ffmpeg/ffprobe"}
    return result


def persist_quality_check(
    db: Session,
    project: ContentProject,
    result: dict[str, Any],
    *,
    render_job_id: Any = None,
) -> QualityCheck:
    record = QualityCheck(
        project_id=project.id,
        render_job_id=render_job_id,
        status=result["status"],
        score=float(result["score"]),
        issues=[*result.get("issues", []), {"severity": "INFO", "code": "EVIDENCE", "message": json.dumps(result.get("evidence", {}), default=str)[:3000]}] if result.get("evidence") else result.get("issues", []),
    )
    db.add(record)
    db.flush()
    return record

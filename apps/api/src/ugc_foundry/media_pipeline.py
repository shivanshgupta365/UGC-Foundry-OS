import hashlib
import mimetypes
import re
import shutil
import subprocess
import uuid
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .local_media import LocalMediaProvider
from .models import (
    Asset,
    AudioMix,
    Brand,
    Campaign,
    CaptionTrack,
    ContentProject,
    NarrationTrack,
    Script,
    Storyboard,
    StoryboardScene,
)
from .storage import LocalFileStorage

settings = get_settings()


class MediaValidationError(RuntimeError):
    def __init__(self, issues: list[dict[str, Any]]):
        self.issues = issues
        super().__init__("; ".join(str(issue["message"]) for issue in issues))


def asset_path(asset: Asset) -> Path:
    root = settings.asset_root.resolve()
    path = (root / asset.storage_key).resolve()
    if root not in path.parents or not path.is_file():
        raise MediaValidationError(
            [{"code": "ASSET_FILE_MISSING", "severity": "BLOCK", "message": f"Asset {asset.id} is missing"}]
        )
    return path


def _save_asset(
    db: Session,
    source: Path,
    *,
    asset_type: str,
    display_name: str,
    content_type: str,
    provider: str,
    prompt: str | None = None,
    model_revision: str | None = None,
    generation_seed: int | None = None,
    generation_settings: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> Asset:
    with source.open("rb") as stream:
        storage_key, digest = LocalFileStorage().save(stream, suffix=source.suffix)
    existing = db.scalar(select(Asset).where(Asset.file_hash == digest))
    if existing:
        (settings.asset_root / storage_key).unlink(missing_ok=True)
        existing.reuse_count += 1
        return existing
    asset = Asset(
        asset_type=asset_type,
        display_name=display_name,
        storage_key=storage_key,
        content_type=content_type,
        file_hash=digest,
        source="GENERATED",
        license="Local model output; operator owns and reviews final use",
        provider=provider,
        prompt=prompt,
        model_revision=model_revision,
        generation_seed=generation_seed,
        generation_settings=generation_settings or {},
        rights_status="APPROVED",
        synthetic=True,
        metadata_json=metadata or {},
        cost=0,
    )
    db.add(asset)
    db.flush()
    return asset


def _project_records(db: Session, project: ContentProject) -> tuple[Storyboard, Script, Brand]:
    if not project.storyboard_id or not project.current_script_id:
        raise MediaValidationError(
            [{"code": "STORYBOARD_REQUIRED", "severity": "BLOCK", "message": "Script and storyboard are required"}]
        )
    storyboard = db.get(Storyboard, project.storyboard_id)
    script = db.get(Script, project.current_script_id)
    campaign = db.get(Campaign, project.campaign_id)
    brand = db.get(Brand, campaign.brand_id) if campaign else None
    if not storyboard or not script or not brand:
        raise MediaValidationError(
            [{"code": "PROJECT_CONTEXT_MISSING", "severity": "BLOCK", "message": "Project context is incomplete"}]
        )
    return storyboard, script, brand


def ensure_scene_assets(
    db: Session,
    project: ContentProject,
    cancel_check: Callable[[], bool] | None = None,
) -> list[Asset]:
    storyboard, _script, brand = _project_records(db, project)
    scenes = db.scalars(
        select(StoryboardScene)
        .where(StoryboardScene.storyboard_id == storyboard.id)
        .order_by(StoryboardScene.scene_number)
    ).all()
    provider = LocalMediaProvider()
    assets: list[Asset] = []
    for scene in scenes:
        if cancel_check and cancel_check():
            raise RuntimeError("Scene asset generation cancelled by operator")
        if scene.asset_id:
            asset = db.get(Asset, scene.asset_id)
            if not asset:
                raise MediaValidationError(
                    [{"code": "SCENE_ASSET_MISSING", "severity": "BLOCK", "message": f"Scene {scene.scene_number} references a missing asset"}]
                )
            asset_path(asset)
            assets.append(asset)
            continue
        seed = int(hashlib.sha256(f"{project.id}:{scene.scene_number}".encode()).hexdigest()[:8], 16)
        prompt = (
            f"Vertical social video frame for {brand.name}. {scene.visual_description}. "
            "Credible creator-native composition, clear product focus, no embedded text, no watermark."
        )
        output = settings.temp_root / f"scene-{scene.id}-{seed}.png"
        provider.generate_image(
            prompt,
            output,
            width=768,
            height=1344,
            seed=seed,
            cancel_check=cancel_check,
        )
        asset = _save_asset(
            db,
            output,
            asset_type="IMAGE",
            display_name=f"scene-{scene.scene_number}.png",
            content_type="image/png",
            provider="local-sdxl-turbo",
            prompt=prompt,
            model_revision=settings.local_image_model_path.name,
            generation_seed=seed,
            generation_settings={"width": 768, "height": 1344, "steps": 2, "guidance": 0},
            metadata={"project_id": str(project.id), "scene_id": str(scene.id)},
        )
        scene.asset_id = asset.id
        scene.config = {
            **(scene.config or {}),
            "asset_fit": "cover",
            "focal_point": {"x": 0.5, "y": 0.5},
            "trim_start_seconds": 0,
            "playback_rate": 1,
        }
        output.unlink(missing_ok=True)
        assets.append(asset)
    db.commit()
    return assets


def regenerate_scene_asset(scene_id: uuid.UUID) -> uuid.UUID:
    from .database import SessionLocal

    with SessionLocal() as db:
        scene = db.get(StoryboardScene, scene_id)
        if not scene:
            raise RuntimeError("Storyboard scene not found")
        storyboard = db.get(Storyboard, scene.storyboard_id)
        project = db.get(ContentProject, storyboard.project_id) if storyboard else None
        if not project:
            raise RuntimeError("Storyboard project is missing")
        _storyboard, _script, brand = _project_records(db, project)
        previous_asset_id = scene.asset_id
        seed = int(
            hashlib.sha256(f"{project.id}:{scene.id}:{uuid.uuid4()}".encode()).hexdigest()[:8],
            16,
        )
        prompt = (
            f"Vertical social video frame for {brand.name}. {scene.visual_description}. "
            "Credible creator-native composition, clear product focus, no embedded text, no watermark."
        )
        output = settings.temp_root / f"scene-regenerate-{scene.id}-{seed}.png"
        LocalMediaProvider().generate_image(prompt, output, width=768, height=1344, seed=seed)
        asset = _save_asset(
            db,
            output,
            asset_type="IMAGE",
            display_name=f"scene-{scene.scene_number}-regenerated.png",
            content_type="image/png",
            provider="local-sdxl-turbo",
            prompt=prompt,
            model_revision=settings.local_image_model_path.name,
            generation_seed=seed,
            generation_settings={"width": 768, "height": 1344, "steps": 2, "guidance": 0},
            metadata={
                "project_id": str(project.id),
                "scene_id": str(scene.id),
                "previous_asset_id": str(previous_asset_id) if previous_asset_id else None,
            },
        )
        asset.parent_asset_id = previous_asset_id
        scene.asset_id = asset.id
        output.unlink(missing_ok=True)
        db.commit()
        return asset.id


def _audio_duration(path: Path) -> float:
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as source:
            return source.getnframes() / float(source.getframerate())
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(result.stdout.strip())


def _caption_cues(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cues: list[dict[str, Any]] = []
    current: list[dict[str, Any]] = []
    for word in words:
        current.append(word)
        punctuation = bool(re.search(r"[.!?,;:]$", str(word["text"])))
        if len(current) >= 5 or punctuation:
            cues.append(
                {
                    "text": " ".join(str(item["text"]) for item in current),
                    "start": float(current[0]["start"]),
                    "end": float(current[-1]["end"]),
                    "words": current,
                }
            )
            current = []
    if current:
        cues.append(
            {
                "text": " ".join(str(item["text"]) for item in current),
                "start": float(current[0]["start"]),
                "end": float(current[-1]["end"]),
                "words": current,
            }
        )
    return cues


def ensure_narration_and_captions(
    db: Session,
    project: ContentProject,
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[NarrationTrack, CaptionTrack]:
    storyboard, script, _brand = _project_records(db, project)
    scenes = db.scalars(
        select(StoryboardScene)
        .where(StoryboardScene.storyboard_id == storyboard.id)
        .order_by(StoryboardScene.scene_number)
    ).all()
    narration = " ".join(scene.narration.strip() for scene in scenes if scene.narration.strip())
    narration = narration or script.full_text.strip()
    if not narration:
        raise MediaValidationError(
            [{"code": "NARRATION_MISSING", "severity": "BLOCK", "message": "Narration text is empty"}]
        )
    existing = db.scalar(
        select(NarrationTrack)
        .where(NarrationTrack.project_id == project.id, NarrationTrack.script_text == narration)
        .order_by(NarrationTrack.created_at.desc())
    )
    if existing:
        caption = db.scalar(
            select(CaptionTrack)
            .where(CaptionTrack.narration_track_id == existing.id)
            .order_by(CaptionTrack.created_at.desc())
        )
        asset = db.get(Asset, existing.asset_id)
        if caption and asset:
            asset_path(asset)
            return existing, caption

    provider = LocalMediaProvider()
    output = settings.temp_root / f"narration-{project.id}-{uuid.uuid4()}.wav"
    provider.synthesize_speech(narration, output, cancel_check=cancel_check)
    duration = _audio_duration(output)
    asset = _save_asset(
        db,
        output,
        asset_type="NARRATION",
        display_name=f"narration-{project.id}.wav",
        content_type="audio/wav",
        provider="local-piper",
        prompt=narration,
        model_revision=settings.local_tts_model_path.name,
        metadata={"project_id": str(project.id), "voice": "en_US-lessac-medium"},
    )
    track = NarrationTrack(
        project_id=project.id,
        asset_id=asset.id,
        voice_id="en_US-lessac-medium",
        script_text=narration,
        duration_seconds=duration,
        synthetic=True,
        model_revision=settings.local_tts_model_path.name,
    )
    db.add(track)
    db.flush()
    transcript = provider.transcribe(output, cancel_check=cancel_check)
    words = transcript.get("words") or []
    if not words:
        raise MediaValidationError(
            [{"code": "CAPTION_ALIGNMENT_FAILED", "severity": "BLOCK", "message": "Whisper returned no word timings"}]
        )
    caption = CaptionTrack(
        project_id=project.id,
        narration_track_id=track.id,
        language=str(transcript.get("language") or "en"),
        words=words,
        cues=_caption_cues(words),
        style={"position": "bottom", "preset": "foundry-bold"},
    )
    db.add(caption)
    db.commit()
    output.unlink(missing_ok=True)
    return track, caption


def _silence_report(path: Path) -> dict[str, Any]:
    process = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(path), "-af", "silencedetect=noise=-42dB:d=0.7", "-f", "null", "-"],
        capture_output=True,
        text=True,
    )
    starts = [float(value) for value in re.findall(r"silence_start: ([0-9.]+)", process.stderr)]
    ends = [float(value) for value in re.findall(r"silence_end: ([0-9.]+)", process.stderr)]
    return {"starts": starts, "ends": ends, "detected_segments": max(len(starts), len(ends))}


def ensure_audio_mix(db: Session, project: ContentProject, narration: NarrationTrack) -> AudioMix:
    existing = db.scalar(
        select(AudioMix)
        .where(AudioMix.project_id == project.id, AudioMix.narration_track_id == narration.id)
        .order_by(AudioMix.created_at.desc())
    )
    if existing and existing.output_asset_id:
        asset = db.get(Asset, existing.output_asset_id)
        if asset:
            asset_path(asset)
            return existing
    narration_asset = db.get(Asset, narration.asset_id)
    if not narration_asset:
        raise MediaValidationError(
            [{"code": "NARRATION_ASSET_MISSING", "severity": "BLOCK", "message": "Narration asset is missing"}]
        )
    narration_path = asset_path(narration_asset)
    music = db.scalar(
        select(Asset)
        .where(
            Asset.asset_type == "MUSIC",
            Asset.rights_status == "APPROVED",
            Asset.deleted_at.is_(None),
        )
        .order_by(Asset.updated_at.desc())
    )
    available_sfx = db.scalars(
        select(Asset)
        .where(
            Asset.asset_type == "SFX",
            Asset.rights_status == "APPROVED",
            Asset.deleted_at.is_(None),
        )
        .order_by(Asset.updated_at.desc())
        .limit(8)
    ).all()
    project_sfx = [
        asset
        for asset in available_sfx
        if str((asset.metadata_json or {}).get("project_id") or "") in {"", str(project.id)}
    ]
    output = settings.temp_root / f"mix-{project.id}-{uuid.uuid4()}.wav"
    command = ["ffmpeg", "-y", "-i", str(narration_path)]
    input_index = 1
    music_index: int | None = None
    if music:
        command.extend(["-stream_loop", "-1", "-i", str(asset_path(music))])
        music_index = input_index
        input_index += 1
    sfx_inputs: list[tuple[Asset, int, float, float, float]] = []
    for asset in project_sfx:
        metadata = asset.metadata_json or {}
        placement = max(0.0, float(metadata.get("placement_seconds", 0)))
        volume = min(1.5, max(0.0, float(metadata.get("mix_volume", 0.65))))
        max_duration = min(10.0, max(0.05, float(metadata.get("max_duration_seconds", 3))))
        command.extend(["-i", str(asset_path(asset))])
        sfx_inputs.append((asset, input_index, placement, volume, max_duration))
        input_index += 1

    filters: list[str] = []
    mix_labels = ["[0:a]"]
    if music_index is not None:
        filters.extend(
            [
                f"[{music_index}:a]atrim=0:{narration.duration_seconds:.3f},volume=0.18[music]",
                "[music][0:a]sidechaincompress=threshold=0.025:ratio=8:attack=15:release=300[ducked]",
            ]
        )
        mix_labels.append("[ducked]")
    for sfx_number, (_asset, ffmpeg_index, placement, volume, max_duration) in enumerate(sfx_inputs):
        delay_ms = round(placement * 1000)
        label = f"sfx{sfx_number}"
        filters.append(
            f"[{ffmpeg_index}:a]atrim=0:{max_duration:.3f},volume={volume:.3f},"
            f"adelay={delay_ms}|{delay_ms}[{label}]"
        )
        mix_labels.append(f"[{label}]")
    filters.append(
        f"{''.join(mix_labels)}amix=inputs={len(mix_labels)}:duration=first:dropout_transition=2,"
        "loudnorm=I=-14:LRA=11:TP=-1.5[aout]"
    )
    command.extend(["-filter_complex", ";".join(filters), "-map", "[aout]"])
    command.extend(["-ar", "48000", "-ac", "2", str(output)])
    subprocess.run(command, check=True, capture_output=True, text=True)
    report = _silence_report(output)
    mixed_asset = _save_asset(
        db,
        output,
        asset_type="AUDIO_MIX",
        display_name=f"audio-mix-{project.id}.wav",
        content_type="audio/wav",
        provider="local-ffmpeg",
        model_revision="ffmpeg",
        generation_settings={"integrated_lufs": -14, "true_peak_dbtp": -1.5, "voice_ducking": bool(music)},
        metadata={
            "narration_track_id": str(narration.id),
            "music_asset_id": str(music.id) if music else None,
            "sfx": [
                {
                    "asset_id": str(asset.id),
                    "placement_seconds": placement,
                    "volume": volume,
                    "max_duration_seconds": max_duration,
                }
                for asset, _index, placement, volume, max_duration in sfx_inputs
            ],
        },
    )
    mix = AudioMix(
        project_id=project.id,
        narration_track_id=narration.id,
        music_asset_id=music.id if music else None,
        sfx_asset_ids=[str(asset.id) for asset, *_rest in sfx_inputs],
        output_asset_id=mixed_asset.id,
        mix_settings={
            "integrated_lufs": -14,
            "true_peak_dbtp": -1.5,
            "voice_ducking": bool(music),
            "sfx": [
                {
                    "asset_id": str(asset.id),
                    "placement_seconds": placement,
                    "volume": volume,
                    "max_duration_seconds": max_duration,
                }
                for asset, _index, placement, volume, max_duration in sfx_inputs
            ],
        },
        loudness_report={"target_lufs": -14, "target_true_peak": -1.5},
        silence_report=report,
    )
    db.add(mix)
    db.commit()
    output.unlink(missing_ok=True)
    return mix


def build_render_manifest(
    db: Session,
    project: ContentProject,
    *,
    job_id: uuid.UUID,
    template_slug: str,
    duration_seconds: float,
) -> tuple[dict[str, Any], Path, Path]:
    storyboard, script, brand = _project_records(db, project)
    scenes = db.scalars(
        select(StoryboardScene)
        .where(StoryboardScene.storyboard_id == storyboard.id)
        .order_by(StoryboardScene.scene_number)
    ).all()
    narration = db.scalar(
        select(NarrationTrack).where(NarrationTrack.project_id == project.id).order_by(NarrationTrack.created_at.desc())
    )
    caption = db.scalar(
        select(CaptionTrack).where(CaptionTrack.project_id == project.id).order_by(CaptionTrack.created_at.desc())
    )
    mix = db.scalar(select(AudioMix).where(AudioMix.project_id == project.id).order_by(AudioMix.created_at.desc()))
    if not narration or not caption or not mix or not mix.output_asset_id:
        raise MediaValidationError(
            [{"code": "AUDIO_PIPELINE_INCOMPLETE", "severity": "BLOCK", "message": "Narration, captions, and audio mix are required"}]
        )
    audio_asset = db.get(Asset, mix.output_asset_id)
    if not audio_asset:
        raise MediaValidationError(
            [{"code": "AUDIO_MIX_MISSING", "severity": "BLOCK", "message": "Mixed audio asset is missing"}]
        )
    workspace = settings.temp_root / f"render-{job_id}"
    public_dir = workspace / "public"
    public_assets = public_dir / "assets"
    public_assets.mkdir(parents=True, exist_ok=True)
    scene_payload = []
    issues: list[dict[str, Any]] = []
    for scene in scenes:
        asset = db.get(Asset, scene.asset_id) if scene.asset_id else None
        if not asset:
            issues.append({"code": "SCENE_ASSET_MISSING", "severity": "BLOCK", "message": f"Scene {scene.scene_number} has no assigned asset"})
            continue
        if asset.rights_status != "APPROVED":
            issues.append({"code": "ASSET_RIGHTS_UNAPPROVED", "severity": "BLOCK", "message": f"Scene {scene.scene_number} asset rights are {asset.rights_status}"})
        source = asset_path(asset)
        suffix = source.suffix or mimetypes.guess_extension(asset.content_type) or ""
        filename = f"{asset.file_hash}{suffix}"
        staged = public_assets / filename
        if not staged.exists():
            try:
                staged.hardlink_to(source)
            except OSError:
                shutil.copy2(source, staged)
        config = scene.config or {}
        raw_focal = config.get("focal_point") or {}
        focal_x = float(config.get("focal_x", raw_focal.get("x", 0.5)))
        focal_y = float(config.get("focal_y", raw_focal.get("y", 0.5)))
        if focal_x > 1:
            focal_x /= 100
        if focal_y > 1:
            focal_y /= 100
        kind = "VIDEO" if asset.content_type.startswith("video/") else "IMAGE"
        scene_payload.append(
            {
                "durationSeconds": scene.duration_seconds,
                "narration": scene.narration,
                "onScreenText": scene.on_screen_text,
                "visualDescription": scene.visual_description,
                "cameraMotion": scene.camera_motion,
                "transition": scene.transition,
                "asset": {
                    "src": f"assets/{filename}",
                    "kind": kind,
                    "fit": config.get("fit", config.get("asset_fit", "cover")),
                    "focalPoint": {"x": focal_x, "y": focal_y},
                    "trimStartSeconds": float(config.get("trim_start", config.get("trim_start_seconds", 0))),
                    "trimEndSeconds": float(config["trim_end"]) if config.get("trim_end") else None,
                    "playbackRate": float(config.get("playback_rate", 1)),
                },
            }
        )
    if issues:
        raise MediaValidationError(issues)
    visual = brand.visual_style or {}
    colors = visual.get("colors") or {}
    props = {
        "templateId": template_slug,
        "title": script.title,
        "hook": next((section["text"] for section in script.sections if section.get("name") == "Hook"), script.title),
        "cta": script.cta,
        "disclosure": "Synthetic or dramatized demonstration" if project.content_declaration != "REAL_TESTIMONIAL" else "Real testimonial - evidence linked",
        "durationSeconds": duration_seconds,
        "brand": {
            "primary": colors.get("primary", "#F2FF74"),
            "background": colors.get("background", "#11120F"),
            "surface": colors.get("surface", "#F4F1E8"),
            "accent": colors.get("accent", "#FF6B4A"),
        },
        "captions": caption.cues,
        "captionStyle": {"position": "bottom", "activeColor": colors.get("primary", "#F2FF74"), "textColor": "#FFFFFF", "backgroundColor": "#11120FCC"},
        "safeZones": {"top": 140, "right": 80, "bottom": 250, "left": 80},
        "scenes": scene_payload,
    }
    return props, public_dir, asset_path(audio_asset)


def prepare_project_media(
    db: Session,
    project: ContentProject,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    scene_assets = ensure_scene_assets(db, project, cancel_check=cancel_check)
    narration, captions = ensure_narration_and_captions(db, project, cancel_check=cancel_check)
    mix = ensure_audio_mix(db, project, narration)
    return {
        "scene_asset_ids": [str(asset.id) for asset in scene_assets],
        "narration_track_id": str(narration.id),
        "caption_track_id": str(captions.id),
        "audio_mix_id": str(mix.id),
    }

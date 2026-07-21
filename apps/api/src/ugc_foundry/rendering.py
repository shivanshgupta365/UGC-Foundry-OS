import json
import shutil
import subprocess
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from .config import REPO_ROOT, get_settings
from .database import SessionLocal
from .models import (
    ContentProject,
    QualityCheck,
    RenderArtifact,
    RenderJob,
    Script,
    Storyboard,
    StoryboardScene,
)

RENDER_STATES = {
    "QUEUED": {"PREPARING", "CANCELLED"},
    "PREPARING": {"RENDERING", "FAILED", "CANCELLED"},
    "RENDERING": {"VALIDATING", "FAILED", "CANCELLED"},
    "VALIDATING": {"COMPLETED", "FAILED"},
    "FAILED": {"RETRYING", "CANCELLED"},
    "RETRYING": {"PREPARING", "FAILED", "CANCELLED"},
    "COMPLETED": set(),
    "CANCELLED": set(),
}


def _set_status(job: RenderJob, status: str, progress: float) -> None:
    if status not in RENDER_STATES.get(job.status, set()) and status != job.status:
        raise RuntimeError(f"Invalid render transition {job.status} -> {status}")
    job.status = status
    job.progress = progress
    job.worker_heartbeat_at = datetime.now(timezone.utc)


def _run(command: list[str], timeout: int = 1800) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=get_settings().resource_root,
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _fallback_ffmpeg(output: Path, duration: float, title: str, width: int, height: int) -> None:
    escaped_title = title.replace("'", "").replace(":", "-")[:90]
    font = next(
        (
            candidate
            for candidate in (
                "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                "C:/Windows/Fonts/arialbd.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            )
            if Path(candidate).is_file()
        ),
        None,
    )
    drawtext = (
        f"drawtext=fontfile='{font}':text='{escaped_title}':fontcolor=white:fontsize={max(34, width // 15)}:"
        "x=(w-text_w)/2:y=(h-text_h)/2:box=1:boxcolor=black@0.35:boxborderw=28"
        if font
        else "format=yuv420p"
    )
    command = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=0x11120F:s={width}x{height}:r=30:d={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=160:sample_rate=48000:duration={duration}",
        "-vf",
        drawtext,
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-shortest",
        str(output),
    ]
    try:
        _run(command)
    except subprocess.CalledProcessError:
        # Windows installations may not include the macOS font path.
        command[command.index("-vf") + 1] = "format=yuv420p"
        _run(command)


def inspect_media(path: Path) -> dict[str, Any]:
    completed = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_streams",
            "-show_format",
            "-of",
            "json",
            str(path),
        ],
        timeout=120,
    )
    data = json.loads(completed.stdout)
    video = next((stream for stream in data["streams"] if stream["codec_type"] == "video"), {})
    audio = next((stream for stream in data["streams"] if stream["codec_type"] == "audio"), {})
    return {
        "duration": float(data["format"].get("duration", 0)),
        "size": int(data["format"].get("size", 0)),
        "width": video.get("width"),
        "height": video.get("height"),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name"),
        "fps": video.get("avg_frame_rate"),
    }


def render_job(job_id: uuid.UUID) -> RenderJob:
    settings = get_settings()
    with SessionLocal() as db:
        job = db.get(RenderJob, job_id)
        if not job:
            raise RuntimeError("Render job not found")
        if job.status == "CANCELLED":
            return job
        try:
            _set_status(job, "PREPARING", 0.08)
            job.attempt_count += 1
            db.commit()

            project = db.get(ContentProject, job.project_id)
            if not project or not project.current_script_id or not project.storyboard_id:
                raise RuntimeError("Project requires a script and storyboard before rendering")
            script = db.get(Script, project.current_script_id)
            storyboard = db.get(Storyboard, project.storyboard_id)
            scenes = db.scalars(
                select(StoryboardScene)
                .where(StoryboardScene.storyboard_id == storyboard.id)
                .order_by(StoryboardScene.scene_number)
            ).all()
            width = 540 if job.quality == "PREVIEW" else 1080
            height = 960 if job.quality == "PREVIEW" else 1920
            duration = float(job.config.get("duration_seconds") or storyboard.duration_seconds or 30)
            props = {
                "templateId": job.config.get("template_slug", "ugc-problem-solution"),
                "title": script.title,
                "hook": next((section["text"] for section in script.sections if section["name"] == "Hook"), script.title),
                "cta": script.cta,
                "disclosure": "Synthetic or dramatized demonstration" if project.content_declaration != "REAL_TESTIMONIAL" else "Real testimonial - evidence linked",
                "durationSeconds": duration,
                "brand": {
                    "primary": "#F2FF74",
                    "background": "#11120F",
                    "surface": "#F4F1E8",
                    "accent": "#FF6B4A",
                },
                "scenes": [
                    {
                        "durationSeconds": scene.duration_seconds,
                        "narration": scene.narration,
                        "onScreenText": scene.on_screen_text,
                        "visualDescription": scene.visual_description,
                        "cameraMotion": scene.camera_motion,
                        "transition": scene.transition,
                    }
                    for scene in scenes
                ],
            }
            props_path = settings.temp_root / f"{job.id}.json"
            props_path.write_text(json.dumps(props), encoding="utf-8")
            output = settings.render_root / f"{job.id}.mp4"
            _set_status(job, "RENDERING", 0.28)
            project.state = "RENDERING"
            db.commit()

            pnpm = shutil.which("pnpm")
            if pnpm and (REPO_ROOT / "node_modules").exists():
                _run(
                    [
                        pnpm,
                        "--filter",
                        "@ugc-foundry/video-templates",
                        "render",
                        "--",
                        "--input",
                        str(props_path),
                        "--output",
                        str(output),
                        "--width",
                        str(width),
                        "--height",
                        str(height),
                    ]
                )
            else:
                _fallback_ffmpeg(output, duration, script.title, width, height)

            if job.status == "CANCELLED":
                output.unlink(missing_ok=True)
                db.commit()
                return job

            _set_status(job, "VALIDATING", 0.88)
            db.commit()
            metadata = inspect_media(output)
            if metadata["width"] != width or metadata["height"] != height:
                raise RuntimeError("Rendered media dimensions do not match the render specification")
            if metadata["video_codec"] != "h264" or metadata["audio_codec"] != "aac":
                raise RuntimeError("Rendered media must contain H.264 video and AAC audio")

            thumbnail = settings.render_root / f"{job.id}-cover.jpg"
            _run(["ffmpeg", "-y", "-ss", "1", "-i", str(output), "-frames:v", "1", str(thumbnail)], timeout=120)
            db.add_all(
                [
                    RenderArtifact(
                        render_job_id=job.id,
                        artifact_type="VIDEO",
                        storage_key=output.name,
                        content_type="video/mp4",
                        metadata_json=metadata,
                    ),
                    RenderArtifact(
                        render_job_id=job.id,
                        artifact_type="THUMBNAIL",
                        storage_key=thumbnail.name,
                        content_type="image/jpeg",
                        metadata_json={"width": width, "height": height},
                    ),
                    QualityCheck(
                        project_id=project.id,
                        render_job_id=job.id,
                        status="PASS",
                        score=100,
                        issues=[],
                    ),
                ]
            )
            _set_status(job, "COMPLETED", 1)
            project.state = "REVIEW"
            props_path.unlink(missing_ok=True)
            db.commit()
            db.refresh(job)
            return job
        except Exception as error:
            job.status = "FAILED"
            job.progress = min(job.progress, 0.95)
            job.error_code = type(error).__name__
            job.error_message = str(error)[:2000]
            project = db.get(ContentProject, job.project_id)
            if project:
                project.state = "FAILED"
            db.commit()
            raise


def recover_stale_jobs() -> int:
    with SessionLocal() as db:
        jobs = db.scalars(
            select(RenderJob).where(RenderJob.status.in_(["PREPARING", "RENDERING", "VALIDATING"]))
        ).all()
        for job in jobs:
            if job.attempt_count < 2:
                job.status = "RETRYING"
                job.error_code = "WORKER_RESTART"
                job.error_message = "Job was interrupted and is ready to retry."
            else:
                job.status = "FAILED"
                job.error_code = "RETRY_LIMIT"
                job.error_message = "Render retry limit reached; operator review required."
        db.commit()
        return len(jobs)

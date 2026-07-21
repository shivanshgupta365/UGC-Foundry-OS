import json
import os
import shutil
import signal
import subprocess
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from .config import REPO_ROOT, get_settings
from .database import SessionLocal
from .media_pipeline import build_render_manifest, prepare_project_media
from .models import (
    ContentProject,
    RenderArtifact,
    RenderJob,
    Script,
    Storyboard,
)
from .quality_gates import persist_quality_check, post_render_quality, pre_render_quality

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


def _render_dimensions(project: ContentProject, quality: str) -> tuple[int, int]:
    """Return a platform-native canvas instead of resizing one vertical master."""
    scale = 0.5 if quality == "PREVIEW" else 1.0
    content_format = project.format.lower()
    platform = project.platform.lower()
    if platform == "instagram" and any(token in content_format for token in ("feed", "post", "carousel")):
        width, height = (1080, 1350)
    elif platform == "youtube" and "thumbnail" in content_format:
        width, height = (1280, 720)
    elif any(token in content_format for token in ("landscape", "16:9")):
        width, height = (1920, 1080)
    elif any(token in content_format for token in ("square", "1:1")):
        width, height = (1080, 1080)
    else:
        width, height = (1080, 1920)
    return max(2, int(width * scale)), max(2, int(height * scale))


def _terminate_process_tree(process: subprocess.Popen[str]) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            check=False,
            capture_output=True,
            text=True,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=5)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def _run(
    command: list[str],
    timeout: int = 1800,
    cancel_check: Callable[[], bool] | None = None,
) -> subprocess.CompletedProcess[str]:
    started = time.monotonic()
    process = subprocess.Popen(
        command,
        cwd=get_settings().resource_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=os.name != "nt",
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    while process.poll() is None:
        if cancel_check and cancel_check():
            _terminate_process_tree(process)
            raise RuntimeError("Render cancelled by operator")
        if time.monotonic() - started > timeout:
            _terminate_process_tree(process)
            raise subprocess.TimeoutExpired(command, timeout)
        time.sleep(0.25)
    stdout, stderr = process.communicate()
    completed = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
    if process.returncode:
        raise subprocess.CalledProcessError(process.returncode, command, stdout, stderr)
    return completed


def _fallback_ffmpeg(
    output: Path,
    duration: float,
    title: str,
    width: int,
    height: int,
    audio: Path,
) -> None:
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
    ]
    command.extend(["-i", str(audio)])
    command.extend([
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
    ])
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
            if not script or not storyboard:
                raise RuntimeError("Project script or storyboard could not be loaded")

            def cancelled() -> bool:
                db.refresh(job)
                return job.status == "CANCELLED"

            prepare_project_media(db, project, cancel_check=cancelled)
            quality = pre_render_quality(db, project)
            persist_quality_check(db, project, quality, render_job_id=job.id)
            db.commit()
            if quality["status"] == "BLOCK":
                raise RuntimeError("Pre-render quality gate blocked the render")
            width, height = _render_dimensions(project, job.quality)
            duration = float(job.config.get("duration_seconds") or storyboard.duration_seconds or 30)
            props, public_dir, audio_path = build_render_manifest(
                db,
                project,
                job_id=job.id,
                template_slug=job.config.get("template_slug", "ugc-problem-solution"),
                duration_seconds=duration,
            )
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
                        "--public-dir",
                        str(public_dir),
                        "--audio",
                        str(audio_path),
                    ],
                    cancel_check=cancelled,
                )
            else:
                if settings.app_env in {"desktop", "production"}:
                    raise RuntimeError("Remotion/pnpm runtime is required for production rendering")
                _fallback_ffmpeg(output, duration, script.title, width, height, audio_path)

            if job.status == "CANCELLED":
                output.unlink(missing_ok=True)
                db.commit()
                return job

            _set_status(job, "VALIDATING", 0.88)
            db.commit()
            metadata = inspect_media(output)
            post_quality = post_render_quality(
                output,
                expected_width=width,
                expected_height=height,
                expected_duration=duration,
            )
            persist_quality_check(db, project, post_quality, render_job_id=job.id)
            if post_quality["status"] == "BLOCK":
                raise RuntimeError("Post-render quality gate blocked the artifact")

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
                ]
            )
            _set_status(job, "COMPLETED", 1)
            project.state = "REVIEW"
            props_path.unlink(missing_ok=True)
            shutil.rmtree(settings.temp_root / f"render-{job.id}", ignore_errors=True)
            db.commit()
            db.refresh(job)
            return job
        except Exception as error:
            db.refresh(job)
            if job.status == "CANCELLED":
                (settings.render_root / f"{job.id}.mp4").unlink(missing_ok=True)
                (settings.temp_root / f"{job.id}.json").unlink(missing_ok=True)
                shutil.rmtree(settings.temp_root / f"render-{job.id}", ignore_errors=True)
                db.commit()
                return job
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

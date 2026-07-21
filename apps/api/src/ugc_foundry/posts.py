import json
import shutil
import subprocess
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import REPO_ROOT, get_settings
from .models import ContentProject, QualityCheck, RenderArtifact, RenderJob, RenderTemplate, Script


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = (
        (
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "C:/Windows/Fonts/arialbd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        )
        if bold
        else (
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "C:/Windows/Fonts/arial.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        )
    )
    path = next((name for name in names if Path(name).is_file()), None)
    return ImageFont.truetype(path, size) if path else ImageFont.load_default()


def _fallback_post_slides(output_dir: Path, props: list[dict[str, object]]) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    headline_font = _font(72, bold=True)
    body_font = _font(38)
    small_font = _font(25, bold=True)
    for index, slide in enumerate(props, 1):
        image = Image.new("RGB", (1080, 1350), "#11120F")
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 1080, 18), fill="#F2FF74")
        draw.text((72, 68), str(slide["eyebrow"]), font=small_font, fill="#F2FF74")
        draw.text((920, 68), f"{index:02d}", font=small_font, fill="#F4F1E8")
        y = 210
        for line in textwrap.wrap(str(slide["headline"]), width=25):
            draw.text((72, y), line, font=headline_font, fill="#F4F1E8")
            y += 88
        y += 50
        for line in textwrap.wrap(str(slide["body"]), width=43):
            draw.text((72, y), line, font=body_font, fill="#C8C5BC")
            y += 56
        draw.rounded_rectangle((72, 1170, 1008, 1270), radius=18, fill="#F2FF74")
        draw.text((105, 1200), str(slide["cta"]), font=small_font, fill="#11120F")
        temporary = output_dir / f"slide-{index:02d}.png.tmp"
        final = output_dir / f"slide-{index:02d}.png"
        image.save(temporary, format="PNG")
        temporary.replace(final)


def render_post_slides(
    db: Session, project: ContentProject, template_slug: str, slide_count: int
) -> RenderJob:
    settings = get_settings()
    if not project.current_script_id:
        raise RuntimeError("Generate a script before rendering post slides")
    template = db.scalar(
        select(RenderTemplate).where(
            RenderTemplate.slug == template_slug,
            RenderTemplate.template_type == "POST",
        )
    )
    if not template:
        raise RuntimeError("Post template is not available")
    script = db.get(Script, project.current_script_id)
    if not script:
        raise RuntimeError("Project script is missing")
    job = RenderJob(
        project_id=project.id,
        template_id=template.id,
        quality="FINAL",
        status="RENDERING",
        progress=0.1,
        attempt_count=1,
        config={"template_slug": template_slug, "slide_count": slide_count},
    )
    db.add(job)
    db.flush()

    sections = script.sections or []
    slide_copy = [
        {
            "headline": script.title,
            "body": "A practical, evidence-aware system you can save and run again.",
            "cta": "Swipe for the workflow →",
        }
    ]
    for section in sections:
        if len(slide_copy) >= slide_count - 1:
            break
        slide_copy.append(
            {
                "headline": section.get("name", "The system"),
                "body": section.get("text", ""),
                "cta": "Keep going →",
            }
        )
    while len(slide_copy) < slide_count - 1:
        slide_copy.append(
            {
                "headline": "Make it repeatable",
                "body": "Preserve the input, sequence, checks and output format so the next run starts ahead.",
                "cta": "Save this system →",
            }
        )
    slide_copy.append(
        {"headline": script.cta, "body": "The full workflow is ready when you are.", "cta": script.cta}
    )
    props = [
        {
            "templateId": template_slug,
            "eyebrow": "UGC FOUNDRY / OPERATOR AI",
            **copy,
            "slide": index + 1,
            "totalSlides": slide_count,
            "brand": {
                "primary": "#F2FF74",
                "background": "#11120F",
                "surface": "#F4F1E8",
                "accent": "#FF6B4A",
            },
        }
        for index, copy in enumerate(slide_copy[:slide_count])
    ]
    input_path = settings.temp_root / f"post-{job.id}.json"
    output_dir = settings.render_root / f"post-{job.id}"
    input_path.write_text(json.dumps(props), encoding="utf-8")
    pnpm = shutil.which("pnpm")
    try:
        if pnpm and (REPO_ROOT / "node_modules").exists():
            subprocess.run(
                [
                    pnpm,
                    "--filter",
                    "@ugc-foundry/video-templates",
                    "post",
                    "--",
                    "--input",
                    str(input_path),
                    "--output-dir",
                    str(output_dir),
                ],
                cwd=get_settings().resource_root,
                check=True,
                capture_output=True,
                text=True,
                timeout=1200,
            )
        else:
            _fallback_post_slides(output_dir, props)
        files = sorted(output_dir.glob("slide-*.png"))
        if len(files) != slide_count:
            raise RuntimeError("Post renderer did not produce the requested slide count")
        for file in files:
            db.add(
                RenderArtifact(
                    render_job_id=job.id,
                    artifact_type="POST_SLIDE",
                    storage_key=str(file.relative_to(settings.render_root)),
                    content_type="image/png",
                    metadata_json={"width": 1080, "height": 1350},
                )
            )
        db.add(
            QualityCheck(
                project_id=project.id,
                render_job_id=job.id,
                status="PASS",
                score=100,
                issues=[],
            )
        )
        job.status = "COMPLETED"
        job.progress = 1
        project.state = "REVIEW"
        db.commit()
        db.refresh(job)
        return job
    except Exception as error:
        job.status = "FAILED"
        job.error_code = type(error).__name__
        job.error_message = str(error)[:2000]
        db.commit()
        raise
    finally:
        input_path.unlink(missing_ok=True)

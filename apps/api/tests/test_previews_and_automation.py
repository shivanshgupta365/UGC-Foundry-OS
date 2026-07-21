import io

from fastapi.testclient import TestClient
from PIL import Image

from ugc_foundry.codex_power import CodexPower
from ugc_foundry.local_media import LocalMediaProvider


def test_uploaded_image_has_inline_preview(client: TestClient):
    image = Image.new("RGB", (32, 32), "#ff684c")
    content = io.BytesIO()
    image.save(content, format="PNG")
    created = client.post(
        "/api/assets",
        files={"file": ("preview.png", content.getvalue(), "image/png")},
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["preview_url"].endswith("/preview")

    preview = client.get(payload["preview_url"])
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("image/png")
    assert preview.headers["content-disposition"] == "inline"
    assert preview.content == content.getvalue()


def test_uploaded_video_is_typed_and_served_inline(client: TestClient):
    content = b"\x00\x00\x00\x18ftypmp42ugc-foundry-preview"
    created = client.post(
        "/api/assets",
        files={"file": ("preview.mp4", content, "video/mp4")},
    )
    assert created.status_code == 201, created.text
    payload = created.json()
    assert payload["asset_type"] == "VIDEO"

    preview = client.get(payload["preview_url"])
    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("video/mp4")
    assert preview.headers["content-disposition"] == "inline"
    assert preview.content == content


def test_ltx_job_imports_output_as_playable_asset(client: TestClient, monkeypatch):
    monkeypatch.setattr(
        LocalMediaProvider,
        "readiness",
        lambda self: {
            "video": {
                "installed": True,
                "checkpoint_installed": True,
                "text_encoder_installed": True,
            }
        },
    )
    monkeypatch.setattr(LocalMediaProvider, "submit_comfy_workflow", lambda self, workflow: "ltx-test-prompt")
    monkeypatch.setattr(
        LocalMediaProvider,
        "comfy_history",
        lambda self, prompt_id: {
            "status": {"status_str": "success", "completed": True},
            "outputs": {
                "11": {
                    "videos": [
                        {
                            "filename": "LTX_00001_.webm",
                            "subfolder": "UGCFoundry",
                            "type": "output",
                        }
                    ]
                }
            },
        },
    )
    video_bytes = b"\x1aE\xdf\xa3ugc-foundry-local-video"
    monkeypatch.setattr(LocalMediaProvider, "download_comfy_output", lambda self, reference: video_bytes)

    created = client.post(
        "/api/local-models/video",
        json={
            "prompt": "A credible creator demonstrates a repeatable workflow at a desk.",
            "width": 512,
            "height": 320,
            "frames": 49,
            "fps": 24,
            "seed": 42,
        },
    )
    assert created.status_code == 202, created.text
    status = client.get(created.json()["status_url"])
    assert status.status_code == 200, status.text
    asset = status.json()["asset"]
    assert status.json()["job"]["status"] == "COMPLETED"
    assert asset["content_type"] == "video/webm"
    assert client.get(asset["preview_url"]).content == video_bytes


def test_codex_stage_run_applies_structured_script_improvement(client: TestClient, monkeypatch):
    project = client.get("/api/projects").json()["items"][0]
    generated = client.post(f"/api/projects/{project['id']}/generate")
    assert generated.status_code == 200, generated.text

    monkeypatch.setattr(
        CodexPower,
        "status",
        lambda self: {
            "enabled": True,
            "installed": True,
            "authenticated": True,
            "automation_ready": True,
            "detail": "Automation test credential",
        },
    )
    improved_script = "A sharper, credible workflow story with a specific problem, demonstration, proof boundary, and CTA."
    monkeypatch.setattr(
        CodexPower,
        "run",
        lambda self, task_type, prompt, context: {
            "summary": "Rebuilt the script around one concrete tension and a visible demonstration.",
            "quality_score": 94,
            "improved_hypothesis": "",
            "improved_hook": "",
            "improved_script": improved_script,
            "improved_script_sections": [
                {"name": "Hook", "text": "Stop rebuilding work you already solved.", "purpose": "Specific interruption"},
                {"name": "Problem", "text": "The recurring task starts from zero every week.", "purpose": "Concrete pain"},
                {"name": "Demonstration", "text": "Show the input, run, review, and saved output.", "purpose": "Visible proof"},
                {"name": "CTA", "text": "Build the reusable workflow.", "purpose": "Conversion"},
            ],
            "scene_improvements": [],
            "media_prompt": "",
            "render_directives": [],
            "platform_improvements": [],
            "recommendations": ["Use a real screen recording."],
            "assumptions": [],
            "evidence_required": ["Operator-recorded product footage."],
            "risks": [],
        },
    )
    created = client.post(
        "/api/automation-studio/runs",
        json={
            "project_id": project["id"],
            "run_type": "IMPROVE_STAGE",
            "operator_input": "Improve this project for a credible creator-native campaign.",
            "use_codex": True,
            "quality_target": "POLISHED",
            "render_quality": "PREVIEW",
            "improvement_stages": ["SCRIPT"],
        },
    )
    assert created.status_code == 202, created.text
    run = client.get(created.json()["poll_url"])
    assert run.status_code == 200, run.text
    assert run.json()["status"] == "COMPLETED"
    assert run.json()["stages"][0]["quality_score"] == 94
    detail = client.get(f"/api/projects/{project['id']}").json()
    assert detail["script"]["full_text"] == improved_script
    assert detail["script"]["version_number"] >= 2

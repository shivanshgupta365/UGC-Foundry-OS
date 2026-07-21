import io
import math
import struct
import uuid
import wave
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from ugc_foundry.config import get_settings
from ugc_foundry.database import SessionLocal
from ugc_foundry.durable_jobs import (
    canonical_hash,
    enqueue_job,
    fail_job,
    lease_next_job,
    recover_expired_jobs,
)
from ugc_foundry.learning import next_mutation_value
from ugc_foundry.media_pipeline import _caption_cues, asset_path, ensure_audio_mix
from ugc_foundry.models import (
    Asset,
    AudioMix,
    AutomationRecipe,
    AutomationRecipeRun,
    Brand,
    DurableJob,
    JobAttempt,
    NarrationTrack,
    Product,
)
from ugc_foundry.publishing import tiktok_chunk_plan
from ugc_foundry.quality_gates import pre_render_quality
from ugc_foundry.rendering import _render_dimensions
from ugc_foundry.scheduler import next_occurrence, schedule_due_recipes
from ugc_foundry.storage import LocalFileStorage


def _tone_asset(db, *, project_id: uuid.UUID, asset_type: str, frequency: float) -> Asset:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(2)
        output.setsampwidth(2)
        output.setframerate(48_000)
        for sample_index in range(48_000):
            sample = int(4_000 * math.sin(2 * math.pi * frequency * sample_index / 48_000))
            packed = struct.pack("<h", sample)
            output.writeframesraw(packed + packed)
    buffer.seek(0)
    key, digest = LocalFileStorage().save(buffer, suffix=".wav")
    asset = Asset(
        asset_type=asset_type,
        display_name=f"pytest-{asset_type.lower()}-{frequency}.wav",
        storage_key=key,
        content_type="audio/wav",
        file_hash=digest,
        source="PYTEST",
        license="pytest fixture",
        rights_status="APPROVED",
        metadata_json={
            "project_id": str(project_id),
            "placement_seconds": 0.2,
            "mix_volume": 0.4,
            "max_duration_seconds": 0.5,
        },
    )
    db.add(asset)
    db.flush()
    return asset


def test_durable_queue_is_idempotent_and_records_attempts():
    key = f"test-idempotency-{uuid.uuid4()}"
    queue = f"test-{uuid.uuid4()}"
    with SessionLocal() as db:
        first = enqueue_job(db, job_type="TEST", payload={"b": 2, "a": 1}, idempotency_key=key, queue=queue)
        second = enqueue_job(db, job_type="TEST", payload={"a": 1, "b": 2}, idempotency_key=key, queue=queue)
        assert first.id == second.id
        db.commit()
        leased = lease_next_job(db, "pytest-worker", queue=queue, lease_seconds=30)
        assert leased and leased.id == first.id
        assert leased.attempt_count == 1
        attempt = db.scalar(select(JobAttempt).where(JobAttempt.job_id == first.id))
        assert attempt and attempt.status == "RUNNING"


def test_failed_job_retries_with_backoff_then_stops():
    key = f"test-retry-{uuid.uuid4()}"
    queue = f"test-{uuid.uuid4()}"
    with SessionLocal() as db:
        job = enqueue_job(db, job_type="TEST", payload={}, idempotency_key=key, max_attempts=2, queue=queue)
        db.commit()
        leased = lease_next_job(db, "pytest-retry", queue=queue)
        assert leased and leased.id == job.id
        fail_job(db, leased, RuntimeError("first failure"))
        db.refresh(leased)
        assert leased.status == "QUEUED"
        leased.available_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        leased_again = lease_next_job(db, "pytest-retry", queue=queue)
        assert leased_again and leased_again.id == job.id
        fail_job(db, leased_again, RuntimeError("final failure"))
        db.refresh(leased_again)
        assert leased_again.status == "FAILED"
        assert leased_again.last_error == "final failure"


def test_expired_lease_is_recovered_after_restart():
    key = f"test-recovery-{uuid.uuid4()}"
    queue = f"test-{uuid.uuid4()}"
    with SessionLocal() as db:
        enqueue_job(db, job_type="TEST", payload={}, idempotency_key=key, queue=queue)
        db.commit()
        leased = lease_next_job(db, "dead-worker", queue=queue)
        assert leased
        leased.lease_expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
        assert recover_expired_jobs(db) == 1
        db.refresh(leased)
        assert leased.status == "QUEUED"
        assert leased.lease_owner is None


def test_canonical_hash_is_order_independent():
    assert canonical_hash({"a": 1, "b": [2, 3]}) == canonical_hash({"b": [2, 3], "a": 1})


def test_timezone_schedule_preserves_local_wall_clock():
    recipe = AutomationRecipe(
        name="IST daily",
        brand_id=uuid.uuid4(),
        product_id=uuid.uuid4(),
        campaign_objective="test",
        cadence={"type": "DAILY", "time": "09:15"},
        timezone="Asia/Kolkata",
    )
    after = datetime(2026, 7, 22, 4, 0, tzinfo=timezone.utc)
    occurrence = next_occurrence(recipe, after)
    assert occurrence == datetime(2026, 7, 22, 3, 45, tzinfo=timezone.utc) + timedelta(days=1)


def test_platform_native_render_dimensions():
    class Project:
        platform = "instagram"
        format = "feed-video"

    assert _render_dimensions(Project(), "FINAL") == (1080, 1350)  # type: ignore[arg-type]
    Project.platform = "tiktok"
    Project.format = "vertical-video"
    assert _render_dimensions(Project(), "PREVIEW") == (540, 960)  # type: ignore[arg-type]
    Project.platform = "youtube"
    Project.format = "thumbnail"
    assert _render_dimensions(Project(), "FINAL") == (1280, 720)  # type: ignore[arg-type]


def test_tiktok_chunk_plan_merges_trailing_bytes_into_final_chunk():
    mib = 1024 * 1024
    assert tiktok_chunk_plan(4 * mib) == (4 * mib, [4 * mib])
    chunk_size, chunks = tiktok_chunk_plan(65 * mib)
    assert chunk_size == 64 * mib
    assert chunks == [65 * mib]
    chunk_size, chunks = tiktok_chunk_plan(129 * mib)
    assert chunk_size == 64 * mib
    assert chunks == [64 * mib, 65 * mib]
    assert sum(chunks) == 129 * mib


def test_caption_cues_are_word_timed_and_punctuation_aware():
    words = [
        {"text": "This", "start": 0.0, "end": 0.2},
        {"text": "works.", "start": 0.2, "end": 0.5},
        {"text": "Try", "start": 0.6, "end": 0.8},
        {"text": "it", "start": 0.8, "end": 1.0},
        {"text": "today", "start": 1.0, "end": 1.2},
    ]
    cues = _caption_cues(words)
    assert [cue["text"] for cue in cues] == ["This works.", "Try it today"]
    assert cues[0]["start"] == 0.0
    assert cues[1]["end"] == 1.2
    assert cues[0]["words"] == words[:2]


def test_controlled_learning_mutations_are_real_and_deterministic():
    first = next_mutation_value("hook", 0, "not-used")
    assert first.startswith("Open with")
    assert next_mutation_value("hook", 0, "not-used") == first
    assert "winner-child" not in first


def test_pre_render_quality_blocks_missing_media_audio_and_captions(client):
    project = client.get("/api/projects").json()["items"][0]
    generated = client.post(f"/api/projects/{project['id']}/generate")
    assert generated.status_code == 200, generated.text
    with SessionLocal() as db:
        from ugc_foundry.models import ContentProject

        result = pre_render_quality(db, db.get(ContentProject, uuid.UUID(project["id"])))
    assert result["status"] == "BLOCK"
    codes = {issue["code"] for issue in result["issues"]}
    assert {"SCENE_ASSET_MISSING", "CAPTIONS_MISSING", "NARRATION_MISSING"} <= codes


def test_audio_mix_uses_narration_music_sfx_ducking_and_normalization(client):
    project_id = uuid.UUID(client.get("/api/projects").json()["items"][0]["id"])
    with SessionLocal() as db:
        from ugc_foundry.models import ContentProject

        project = db.get(ContentProject, project_id)
        assert project
        narration_asset = _tone_asset(db, project_id=project.id, asset_type="NARRATION", frequency=310)
        music_asset = _tone_asset(db, project_id=project.id, asset_type="MUSIC", frequency=120)
        sfx_asset = _tone_asset(db, project_id=project.id, asset_type="SFX", frequency=880)
        narration = NarrationTrack(
            project_id=project.id,
            asset_id=narration_asset.id,
            voice_id="pytest-voice",
            script_text="Audible narration fixture.",
            duration_seconds=1.0,
            synthetic=True,
            model_revision="pytest",
        )
        db.add(narration)
        db.commit()
        mix = ensure_audio_mix(db, project, narration)
        assert isinstance(mix, AudioMix)
        assert mix.music_asset_id == music_asset.id
        assert str(sfx_asset.id) in mix.sfx_asset_ids
        assert mix.mix_settings["voice_ducking"] is True
        assert mix.mix_settings["integrated_lufs"] == -14
        output_asset = db.get(Asset, mix.output_asset_id)
        assert output_asset and asset_path(output_asset).stat().st_size > 1_000


def test_stale_schedule_is_skipped_once_without_catchup_burst(client):
    del client
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        brand = db.scalar(select(Brand))
        product = db.scalar(select(Product))
        assert brand and product
        recipe = AutomationRecipe(
            name=f"missed-{uuid.uuid4()}",
            brand_id=brand.id,
            product_id=product.id,
            campaign_objective="test",
            cadence={"type": "DAILY", "time": "09:00", "grace_minutes": 5},
            timezone="UTC",
            state="ACTIVE",
            next_run_at=now - timedelta(days=3),
        )
        db.add(recipe)
        db.commit()
        recipe_id = recipe.id
    result = schedule_due_recipes(now)
    assert result["skipped"] >= 1
    with SessionLocal() as db:
        runs = db.scalars(
            select(AutomationRecipeRun).where(AutomationRecipeRun.recipe_id == recipe_id)
        ).all()
        assert len(runs) == 1
        assert runs[0].status == "SKIPPED"
        recipe = db.get(AutomationRecipe, recipe_id)
        assert recipe and recipe.next_run_at
        persisted_next_run = recipe.next_run_at.replace(tzinfo=timezone.utc)
        assert persisted_next_run > now


def test_loopback_nonce_protects_private_api(client):
    settings = get_settings()
    previous = settings.api_bearer_nonce
    settings.api_bearer_nonce = "pytest-desktop-nonce"
    try:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/projects").status_code == 401
        assert (
            client.get(
                "/api/projects",
                headers={"X-UGC-Foundry-Nonce": "pytest-desktop-nonce"},
            ).status_code
            == 200
        )
    finally:
        settings.api_bearer_nonce = previous


def test_direct_publication_stays_pending_until_explicit_approval(client):
    project = client.get("/api/projects").json()["items"][0]
    settings = get_settings()
    previous = settings.inline_jobs
    settings.inline_jobs = False
    try:
        created = client.post(
            "/api/publications",
            json={
                "project_id": project["id"],
                "platform": "tiktok",
                "mode": "DIRECT",
                "consent": False,
                "metadata": {"privacy_level": "SELF_ONLY"},
            },
        )
        assert created.status_code == 201, created.text
        publication = created.json()
        assert publication["status"] == "PENDING_APPROVAL"
        approvals = client.get("/api/approvals?status=PENDING").json()["items"]
        approval = next(item for item in approvals if item["requested_payload"].get("publication_id") == publication["id"])
        decided = client.post(
            f"/api/approvals/{approval['id']}/approve",
            json={"decision": "APPROVED", "notes": "pytest explicit consent"},
        )
        assert decided.status_code == 200, decided.text
        refreshed = client.get(f"/api/publications/{publication['id']}/status").json()
        assert refreshed["status"] == "QUEUED"
        with SessionLocal() as db:
            job = next(
                (
                    item
                    for item in db.scalars(
                        select(DurableJob).where(DurableJob.job_type == "PUBLISH_CONTENT")
                    ).all()
                    if item.payload.get("publication_id") == publication["id"]
                ),
                None,
            )
            assert job and job.status == "QUEUED"
    finally:
        settings.inline_jobs = previous


def test_scene_edit_invalidates_active_render(client):
    project = client.get("/api/projects").json()["items"][0]
    generated = client.post(f"/api/projects/{project['id']}/generate")
    assert generated.status_code == 200, generated.text
    detail = client.get(f"/api/projects/{project['id']}").json()
    scene = detail["storyboard"]["scenes"][0]
    updated = client.patch(
        f"/api/storyboard-scenes/{scene['id']}",
        json={"duration_seconds": scene["duration_seconds"] + 0.25, "camera_motion": "pan-left"},
    )
    assert updated.status_code == 200, updated.text
    refreshed = client.get(f"/api/projects/{project['id']}").json()
    assert refreshed["project"]["state"] == "ASSET_PREPARATION"
    assert refreshed["storyboard"]["duration_seconds"] > detail["storyboard"]["duration_seconds"]

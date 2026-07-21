import hashlib
import json
import logging
import os
import signal
import socket
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .config import get_settings
from .database import SessionLocal
from .models import DurableJob, JobAttempt

logger = logging.getLogger("ugc_foundry.durable_jobs")


def canonical_hash(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(encoded).hexdigest()


def enqueue_job(
    db: Session,
    *,
    job_type: str,
    payload: dict[str, Any],
    idempotency_key: str | None = None,
    queue: str = "pipeline",
    priority: int = 100,
    max_attempts: int = 3,
    available_at: datetime | None = None,
) -> DurableJob:
    key = idempotency_key or f"{job_type}:{canonical_hash(payload)}"
    existing = db.scalar(select(DurableJob).where(DurableJob.idempotency_key == key))
    if existing:
        return existing
    job = DurableJob(
        queue=queue,
        job_type=job_type,
        status="QUEUED",
        idempotency_key=key,
        payload=payload,
        priority=priority,
        max_attempts=max_attempts,
        available_at=available_at or datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()
    return job


def lease_next_job(
    db: Session,
    worker_id: str,
    *,
    queue: str | None = None,
    lease_seconds: int = 120,
) -> DurableJob | None:
    now = datetime.now(timezone.utc)
    query = select(DurableJob).where(
        DurableJob.deleted_at.is_(None),
        DurableJob.cancel_requested.is_(False),
        DurableJob.available_at <= now,
        or_(
            DurableJob.status == "QUEUED",
            (DurableJob.status == "RUNNING") & (DurableJob.lease_expires_at < now),
        ),
    )
    if queue:
        query = query.where(DurableJob.queue == queue)
    job = db.scalar(
        query.order_by(DurableJob.priority.asc(), DurableJob.created_at.asc()).limit(1)
    )
    if not job:
        return None
    job.status = "RUNNING"
    job.lease_owner = worker_id
    job.heartbeat_at = now
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    job.attempt_count += 1
    db.add(
        JobAttempt(
            job_id=job.id,
            attempt_number=job.attempt_count,
            worker_id=worker_id,
            status="RUNNING",
        )
    )
    db.commit()
    db.refresh(job)
    return job


def heartbeat_job(db: Session, job: DurableJob, *, lease_seconds: int = 120) -> None:
    now = datetime.now(timezone.utc)
    job.heartbeat_at = now
    job.lease_expires_at = now + timedelta(seconds=lease_seconds)
    db.commit()


def complete_job(db: Session, job: DurableJob, telemetry: dict[str, Any] | None = None) -> None:
    now = datetime.now(timezone.utc)
    job.status = "COMPLETED"
    job.lease_owner = None
    job.lease_expires_at = None
    attempt = db.scalar(
        select(JobAttempt).where(
            JobAttempt.job_id == job.id,
            JobAttempt.attempt_number == job.attempt_count,
        )
    )
    if attempt:
        attempt.status = "COMPLETED"
        attempt.completed_at = now
        attempt.telemetry = telemetry or {}
    db.commit()


def fail_job(db: Session, job: DurableJob, error: Exception) -> None:
    now = datetime.now(timezone.utc)
    attempt = db.scalar(
        select(JobAttempt).where(
            JobAttempt.job_id == job.id,
            JobAttempt.attempt_number == job.attempt_count,
        )
    )
    message = str(error)[:4000]
    if attempt:
        attempt.status = "FAILED"
        attempt.completed_at = now
        attempt.error = message
    job.last_error = message
    job.lease_owner = None
    job.lease_expires_at = None
    if job.cancel_requested:
        job.status = "CANCELLED"
    elif job.attempt_count >= job.max_attempts:
        job.status = "FAILED"
    else:
        job.status = "QUEUED"
        job.available_at = now + timedelta(seconds=min(300, 2 ** job.attempt_count * 5))
    db.commit()


def recover_expired_jobs(db: Session | None = None) -> int:
    owns_session = db is None
    session = db or SessionLocal()
    try:
        now = datetime.now(timezone.utc)
        jobs = session.scalars(
            select(DurableJob).where(
                DurableJob.status == "RUNNING",
                DurableJob.lease_expires_at < now,
            )
        ).all()
        for job in jobs:
            job.status = "QUEUED" if job.attempt_count < job.max_attempts else "FAILED"
            job.lease_owner = None
            job.lease_expires_at = None
            job.last_error = "Worker lease expired; recovered after restart"
        session.commit()
        return len(jobs)
    finally:
        if owns_session:
            session.close()


def cancel_job(db: Session, job: DurableJob) -> DurableJob:
    job.cancel_requested = True
    if job.status == "QUEUED":
        job.status = "CANCELLED"
    db.commit()
    return job


def _dispatch(job: DurableJob) -> dict[str, Any]:
    payload = job.payload
    if job.job_type == "LEGACY_PIPELINE_RUN":
        from .automation_pipeline import execute_pipeline_run

        execute_pipeline_run(uuid.UUID(str(payload["run_id"])))
        return {"run_id": str(payload["run_id"])}
    if job.job_type == "RENDER_PROJECT":
        from .rendering import render_job

        render_job(uuid.UUID(str(payload["render_job_id"])))
        return {"render_job_id": str(payload["render_job_id"])}
    if job.job_type == "AUTOMATION_RECIPE_RUN":
        from .automation_engine import execute_recipe_run

        execute_recipe_run(uuid.UUID(str(payload["recipe_run_id"])))
        return {"recipe_run_id": str(payload["recipe_run_id"])}
    if job.job_type == "PUBLISH_CONTENT":
        from .publishing import execute_publication

        execute_publication(uuid.UUID(str(payload["publication_id"])))
        return {"publication_id": str(payload["publication_id"])}
    if job.job_type == "SYNC_ANALYTICS":
        from .publishing import sync_publication_analytics

        sync_publication_analytics(uuid.UUID(str(payload["publication_id"])))
        return {"publication_id": str(payload["publication_id"])}
    if job.job_type == "POLL_PUBLICATION":
        from .publishing import poll_publication_status

        result = poll_publication_status(uuid.UUID(str(payload["publication_id"])))
        return {"publication_id": str(payload["publication_id"]), "status": result.get("status")}
    if job.job_type == "CODEX_RUN":
        from .codex_power import execute_codex_run

        execute_codex_run(uuid.UUID(str(payload["codex_run_id"])))
        return {"codex_run_id": str(payload["codex_run_id"])}
    if job.job_type == "PRODUCT_INTAKE":
        from .product_intake import execute_product_intake

        execute_product_intake(uuid.UUID(str(payload["product_intake_id"])))
        return {"product_intake_id": str(payload["product_intake_id"])}
    if job.job_type == "ANALYZE_EXPERIMENT":
        from .learning import analyze_experiment

        return analyze_experiment(
            uuid.UUID(str(payload["experiment_id"])),
            min_views=int(payload.get("min_views", 1000)),
            min_observation_hours=int(payload.get("min_observation_hours", 24)),
        )
    if job.job_type == "NEXT_BATCH":
        from .learning import generate_next_batch

        return generate_next_batch(
            uuid.UUID(str(payload["experiment_id"])),
            count=int(payload.get("count", 3)),
            mutation_axes=list(payload.get("mutation_axes") or []),
            platform=str(payload["platform"]) if payload.get("platform") else None,
        )
    if job.job_type == "REGENERATE_SCENE":
        from .media_pipeline import regenerate_scene_asset

        asset_id = regenerate_scene_asset(uuid.UUID(str(payload["scene_id"])))
        return {"scene_id": str(payload["scene_id"]), "asset_id": str(asset_id)}
    raise RuntimeError(f"Unsupported durable job type: {job.job_type}")


def execute_job(job_id: uuid.UUID, worker_id: str = "inline") -> None:
    with SessionLocal() as db:
        job = db.get(DurableJob, job_id)
        if not job or job.status in {"COMPLETED", "CANCELLED"}:
            return
        if job.status != "RUNNING":
            job.status = "RUNNING"
            job.lease_owner = worker_id
            job.lease_expires_at = datetime.now(timezone.utc) + timedelta(minutes=30)
            job.heartbeat_at = datetime.now(timezone.utc)
            job.attempt_count += 1
            db.add(
                JobAttempt(
                    job_id=job.id,
                    attempt_number=job.attempt_count,
                    worker_id=worker_id,
                    status="RUNNING",
                )
            )
            db.commit()
        try:
            telemetry = _dispatch(job)
            db.expire_all()
            job = db.get(DurableJob, job_id)
            if job:
                complete_job(db, job, telemetry)
        except Exception as error:
            db.rollback()
            job = db.get(DurableJob, job_id)
            if job:
                fail_job(db, job, error)
            raise


def dispatch_job(db: Session, job: DurableJob) -> None:
    db.commit()
    if get_settings().inline_jobs:
        execute_job(job.id)


def worker_main(
    *,
    queue: str | None = None,
    poll_seconds: float = 1.0,
    stop_when: Callable[[], bool] | None = None,
) -> None:
    worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"
    running = True

    def stop(*_: Any) -> None:
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    recover_expired_jobs()
    logger.info("Durable worker started id=%s queue=%s", worker_id, queue or "all")
    while running and not (stop_when and stop_when()):
        with SessionLocal() as db:
            job = lease_next_job(db, worker_id, queue=queue)
        if not job:
            time.sleep(poll_seconds)
            continue
        try:
            execute_job(job.id, worker_id)
        except Exception:
            logger.exception("Durable job failed id=%s type=%s", job.id, job.job_type)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    worker_main()

import logging
import signal
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select

from .automation_engine import create_recipe_run
from .config import get_settings
from .database import SessionLocal
from .durable_jobs import dispatch_job, enqueue_job, recover_expired_jobs
from .models import AutomationRecipe, AutomationRecipeRun, Publication, PublicMediaGrant

logger = logging.getLogger("ugc_foundry.scheduler")
settings = get_settings()
running = True


def _aware_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _timezone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError:
        logger.warning("Unknown recipe timezone %s; falling back to UTC", name)
        return ZoneInfo("UTC")


def next_occurrence(recipe: AutomationRecipe, after: datetime) -> datetime | None:
    cadence = recipe.cadence or {}
    cadence_type = str(cadence.get("type", "MANUAL")).upper()
    if cadence_type == "MANUAL":
        return None
    zone = _timezone(recipe.timezone)
    local_after = _aware_utc(after).astimezone(zone)
    if cadence_type == "INTERVAL":
        minutes = max(5, int(cadence.get("interval_minutes", 1440)))
        return (local_after + timedelta(minutes=minutes)).astimezone(timezone.utc)

    raw_time = str(cadence.get("time", "09:00"))
    try:
        hour, minute = (int(part) for part in raw_time.split(":", 1))
    except (TypeError, ValueError):
        hour, minute = 9, 0
    candidate = local_after.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if candidate <= local_after:
        candidate += timedelta(days=1)
    if cadence_type == "WEEKLY":
        target = int(cadence.get("weekday", 0)) % 7
        candidate += timedelta(days=(target - candidate.weekday()) % 7)
    elif cadence_type != "DAILY":
        raise ValueError(f"Unsupported cadence type: {cadence_type}")
    return candidate.astimezone(timezone.utc)


def schedule_due_recipes(now: datetime | None = None) -> dict[str, int]:
    now = _aware_utc(now or datetime.now(timezone.utc))
    started = skipped = 0
    with SessionLocal() as db:
        recipes = db.scalars(
            select(AutomationRecipe).where(
                AutomationRecipe.deleted_at.is_(None),
                AutomationRecipe.state == "ACTIVE",
                AutomationRecipe.next_run_at.is_not(None),
                AutomationRecipe.next_run_at <= now,
            )
        ).all()
        for recipe in recipes:
            scheduled_for = _aware_utc(recipe.next_run_at) if recipe.next_run_at else None
            if not scheduled_for:
                continue
            grace = int((recipe.cadence or {}).get("grace_minutes", settings.missed_run_grace_minutes))
            next_run = next_occurrence(recipe, scheduled_for)
            while next_run and next_run <= now:
                next_run = next_occurrence(recipe, next_run)
            recipe.next_run_at = next_run
            if now - scheduled_for > timedelta(minutes=max(0, grace)):
                db.add(
                    AutomationRecipeRun(
                        recipe_id=recipe.id,
                        status="SKIPPED",
                        trigger_type="SCHEDULED",
                        scheduled_for=scheduled_for,
                        input_snapshot={"reason": "MISSED_GRACE_WINDOW", "grace_minutes": grace},
                        output_snapshot={},
                        completed_at=now,
                    )
                )
                skipped += 1
                db.commit()
                continue
            db.commit()
            create_recipe_run(db, recipe, trigger_type="SCHEDULED", scheduled_for=scheduled_for)
            started += 1
    return {"started": started, "skipped": skipped}


def schedule_publication_work(now: datetime | None = None) -> dict[str, int]:
    now = now or datetime.now(timezone.utc)
    queued = polled = analytics = grants_closed = 0
    jobs = []
    with SessionLocal() as db:
        due = db.scalars(
            select(Publication).where(
                Publication.status == "SCHEDULED",
                Publication.scheduled_for.is_not(None),
                Publication.scheduled_for <= now,
            )
        ).all()
        for publication in due:
            publication.status = "QUEUED"
            jobs.append(
                enqueue_job(
                    db,
                    job_type="PUBLISH_CONTENT",
                    payload={"publication_id": str(publication.id)},
                    idempotency_key=f"scheduled-publish:{publication.id}",
                    queue="publishing",
                )
            )
            queued += 1

        processing = db.scalars(
            select(Publication).where(Publication.status == "PROCESSING")
        ).all()
        for publication in processing:
            jobs.append(
                enqueue_job(
                    db,
                    job_type="POLL_PUBLICATION",
                    payload={"publication_id": str(publication.id)},
                    idempotency_key=f"poll:{publication.id}:{now.strftime('%Y%m%d%H%M')}",
                    queue="publishing",
                    max_attempts=8,
                )
            )
            polled += 1

        published = db.scalars(
            select(Publication).where(Publication.status == "PUBLISHED")
        ).all()
        for publication in published:
            jobs.append(
                enqueue_job(
                    db,
                    job_type="SYNC_ANALYTICS",
                    payload={"publication_id": str(publication.id)},
                    idempotency_key=f"analytics:{publication.id}:{now.date().isoformat()}",
                    queue="analytics",
                )
            )
            analytics += 1

        expired = db.scalars(
            select(PublicMediaGrant).where(
                PublicMediaGrant.status == "ACTIVE",
                PublicMediaGrant.expires_at <= now,
            )
        ).all()
        for grant in expired:
            grant.status = "EXPIRED"
            grants_closed += 1
        db.commit()
        for job in jobs:
            dispatch_job(db, job)
    return {
        "queued": queued,
        "polled": polled,
        "analytics": analytics,
        "grants_closed": grants_closed,
    }


def tick() -> dict[str, object]:
    return {
        "recovered_jobs": recover_expired_jobs(),
        "recipes": schedule_due_recipes(),
        "publications": schedule_publication_work(),
    }


def main() -> None:
    global running
    logging.basicConfig(level=logging.INFO)

    def stop(*_: object) -> None:
        global running
        running = False

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    logger.info("Durable desktop scheduler started")
    while running:
        try:
            logger.info("Scheduler tick result=%s", tick())
        except Exception:
            logger.exception("Scheduler tick failed")
        time.sleep(settings.scheduler_poll_seconds)


if __name__ == "__main__":
    main()

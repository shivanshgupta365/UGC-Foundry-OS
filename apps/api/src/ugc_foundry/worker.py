import uuid

import dramatiq
from dramatiq.brokers.redis import RedisBroker

from .config import get_settings
from .rendering import render_job

settings = get_settings()
broker = RedisBroker(url=settings.redis_url)
dramatiq.set_broker(broker)


@dramatiq.actor(queue_name="render", max_retries=2, min_backoff=2000, max_backoff=30000)
def render_project(job_id: str) -> None:
    render_job(uuid.UUID(job_id))

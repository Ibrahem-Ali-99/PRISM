from celery import Celery
from prism_api.config import settings

celery_app = Celery(
    "prism",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["prism_workers.tasks"],
)
celery_app.conf.update(
    task_track_started=True,
    result_expires=3600,
    task_default_queue="default",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    task_routes={"prism.*": {"queue": "default"}},
)
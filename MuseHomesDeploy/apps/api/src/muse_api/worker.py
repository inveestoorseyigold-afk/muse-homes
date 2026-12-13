from celery import Celery

from muse_api.config import get_settings

settings = get_settings()
celery_app = Celery("muse_homes", broker=settings.celery_broker_url)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_track_started=True,
    broker_connection_retry_on_startup=True,
)
celery_app.autodiscover_tasks(["muse_api"])


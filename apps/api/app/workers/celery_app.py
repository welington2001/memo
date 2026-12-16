"""Worker Celery (produção). Execute: celery -A app.workers.celery_app worker -l info"""
from celery import Celery

from app.core.config import get_settings
from app.workers.pipeline import process_recording

_s = get_settings()
celery = Celery("memo", broker=_s.celery_broker_url, backend=None)
celery.conf.update(task_acks_late=True, worker_prefetch_multiplier=1, task_reject_on_worker_lost=True)


@celery.task(name="memo.process_recording", max_retries=3, default_retry_delay=60)
def process_recording_task(recording_id: str, stages: list[str] | None = None, template: str | None = None):
    process_recording(recording_id, tuple(stages) if stages else None, template)

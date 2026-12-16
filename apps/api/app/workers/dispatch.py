"""Despacho do pipeline: Celery quando MEMO_CELERY_BROKER_URL está definido; senão, background da API."""
from fastapi import BackgroundTasks

from app.core.config import get_settings
from app.workers.pipeline import process_recording


def enqueue(background: BackgroundTasks, recording_id: str, stages: tuple[str, ...] | None = None,
            template: str | None = None):
    if get_settings().celery_broker_url:
        from app.workers.celery_app import process_recording_task  # import tardio: Celery é opcional

        process_recording_task.delay(recording_id, list(stages) if stages else None, template)
    else:
        background.add_task(process_recording, recording_id, stages, template)

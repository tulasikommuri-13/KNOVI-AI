from __future__ import annotations

import asyncio
import logging
from typing import Set

from app.core.config import get_settings
from app.core.monitoring import DOCUMENT_JOBS_QUEUE_DEPTH

logger = logging.getLogger(__name__)

# Optional Celery app when REDIS_URL is configured
celery_app = None
_settings = get_settings()
if _settings.redis_configured:
    try:
        from celery import Celery

        celery_app = Celery(
            "knovi_ai",
            broker=_settings.REDIS_URL,
            backend=_settings.REDIS_URL,
        )
        celery_app.conf.update(
            task_serializer="json",
            accept_content=["json"],
            result_serializer="json",
            timezone="UTC",
            enable_utc=True,
            task_acks_late=True,
            worker_prefetch_multiplier=1,
            task_always_eager=_settings.CELERY_ALWAYS_EAGER,
        )

        @celery_app.task(name="knovi.process_document", bind=True, max_retries=2)
        def celery_process_document(self, document_id: str, user_id: str, is_reprocess: bool = False):
            from app.tasks.pipeline import process_document_pipeline

            try:
                asyncio.run(process_document_pipeline(document_id, user_id, is_reprocess))
            except Exception as exc:
                raise self.retry(exc=exc, countdown=5)

    except Exception as exc:
        logger.warning("Celery setup failed (%s); falling back to in-process asyncio queue.", exc)
        celery_app = None


class BackgroundJobDispatcher:
    """Dispatches document processing to Celery+Redis when configured, else bounded asyncio tasks."""

    def __init__(self) -> None:
        self._semaphore: asyncio.Semaphore | None = None
        self._active_doc_ids: Set[str] = set()

    def _get_sem(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(get_settings().MAX_CONCURRENT_JOBS)
        return self._semaphore

    @property
    def mode(self) -> str:
        return "celery_redis" if celery_app is not None else "in_process_asyncio"

    @property
    def active_count(self) -> int:
        return len(self._active_doc_ids)

    async def enqueue(self, document_id: str, user_id: str, is_reprocess: bool = False) -> str:
        # Task deduplication guard
        if document_id in self._active_doc_ids:
            return "already_queued"

        if celery_app is not None:
            try:
                celery_app.send_task(
                    "knovi.process_document",
                    args=[document_id, user_id, is_reprocess],
                )
                return "celery_redis"
            except Exception as exc:
                logger.warning("Redis enqueue failed (%s); running via local asyncio worker.", exc)

        self._active_doc_ids.add(document_id)
        DOCUMENT_JOBS_QUEUE_DEPTH.set(len(self._active_doc_ids))
        asyncio.create_task(self._run_local(document_id, user_id, is_reprocess))
        return "in_process_asyncio"

    async def _run_local(self, document_id: str, user_id: str, is_reprocess: bool) -> None:
        from app.tasks.pipeline import process_document_pipeline

        sem = self._get_sem()
        try:
            async with sem:
                await process_document_pipeline(document_id, user_id, is_reprocess)
        finally:
            self._active_doc_ids.discard(document_id)
            DOCUMENT_JOBS_QUEUE_DEPTH.set(len(self._active_doc_ids))


dispatcher = BackgroundJobDispatcher()

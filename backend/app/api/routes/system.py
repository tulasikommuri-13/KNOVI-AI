from __future__ import annotations

from fastapi import APIRouter, Response

from app.core.config import get_settings
from app.core.monitoring import metrics_payload, tracer
from app.database.connection import db_manager
from app.services.embeddings.vector_store import vector_store
from app.services.llm_client import llm_client
from app.tasks.celery_app import dispatcher

router = APIRouter(tags=["System"])


@router.get("/health")
async def health():
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.APP_ENV,
        "database": await db_manager.status(),
        "queue": {
            "mode": dispatcher.mode,
            "redis_configured": settings.redis_configured,
            "active_jobs": dispatcher.active_count,
        },
        "embeddings": vector_store.status(),
        "llm": {
            "configured": llm_client.configured,
            "provider": "groq" if llm_client.configured else "local_extractive_fallback",
            "model": llm_client.model if llm_client.configured else None,
        },
        "monitoring": {
            "prometheus_enabled": settings.PROMETHEUS_ENABLED,
            "langfuse_configured": settings.langfuse_configured,
            "langfuse_active": tracer.active,
        },
    }


@router.get("/metrics")
async def metrics():
    return Response(
        content=metrics_payload(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )

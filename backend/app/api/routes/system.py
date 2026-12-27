
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials

from app.core.config import get_settings
from app.core.monitoring import metrics_payload, tracer
from app.database.connection import db_manager
from app.services.embeddings.vector_store import vector_store
from app.services.llm_client import llm_client
from app.tasks.celery_app import dispatcher

router = APIRouter(tags=["System"])

security = HTTPBasic()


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


async def verify_metrics_credentials(
    credentials: HTTPBasicCredentials = Depends(security),
):
    settings = get_settings()

    correct_username = secrets.compare_digest(
        credentials.username.encode("utf-8"),
        settings.METRICS_USERNAME.encode("utf-8"),
    )
    correct_password = secrets.compare_digest(
        credentials.password.encode("utf-8"),
        settings.METRICS_PASSWORD.encode("utf-8"),
    )

    if not settings.METRICS_USERNAME or not settings.METRICS_PASSWORD:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Metrics authentication is not configured.",
        )

    if not (correct_username and correct_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid metrics credentials.",
            headers={"WWW-Authenticate": "Basic"},
        )


@router.get("/metrics")
async def metrics(
    _: None = Depends(verify_metrics_credentials),
):
    return Response(
        content=metrics_payload(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )

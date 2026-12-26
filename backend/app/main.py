from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.routes import (
    audio,
    auth,
    chat,
    dashboard,
    documents,
    graph,
    insights,
    search,
    study,
    system,
)
from app.core.config import get_settings
from app.core.logging_config import setup_logging
from app.core.monitoring import PrometheusMiddleware
from app.core.rate_limiter import limiter
from app.database.connection import db_manager

settings = get_settings()
setup_logging(settings.LOG_LEVEL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await db_manager.connect()
    yield
    await db_manager.close()


app = FastAPI(
    title="KNOVI-AI API",
    description="AI-Powered Personal Knowledge Graph Builder — REST API",
    version="1.0.0",
    lifespan=lifespan,
)

# Rate limiting
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Prometheus metrics middleware
if settings.PROMETHEUS_ENABLED:
    app.add_middleware(PrometheusMiddleware)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred.", "type": type(exc).__name__},
    )


# Register routers
app.include_router(system.router)
app.include_router(auth.router)
app.include_router(dashboard.router)
app.include_router(documents.router)
app.include_router(graph.router)
app.include_router(search.router)
app.include_router(chat.router)
app.include_router(insights.router)
app.include_router(audio.router)
app.include_router(study.router)


@app.get("/")
async def root():
    return {
        "name": "KNOVI-AI",
        "tagline": "Your Knowledge. Connected. Intelligent.",
        "docs": "/docs",
        "health": "/health",
    }

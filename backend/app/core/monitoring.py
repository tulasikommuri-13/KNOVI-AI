from __future__ import annotations

import logging
import time
from typing import Any, Dict, Optional

from fastapi import Request
from prometheus_client import Counter, Gauge, Histogram, generate_latest
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Prometheus metrics
HTTP_REQUESTS_TOTAL = Counter(
    "knovi_http_requests_total",
    "Total HTTP requests handled by KNOVI-AI",
    ["method", "endpoint", "status"],
)
HTTP_REQUEST_DURATION = Histogram(
    "knovi_http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "endpoint"],
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)
HTTP_ACTIVE_REQUESTS = Gauge(
    "knovi_http_active_requests",
    "Number of in-flight HTTP requests",
)
DOCUMENT_JOBS_QUEUE_DEPTH = Gauge(
    "knovi_document_queue_depth",
    "Current number of queued/running document processing jobs",
)
DOCUMENT_PROCESSED_TOTAL = Counter(
    "knovi_documents_processed_total",
    "Total documents processed",
    ["status"],
)
AI_REQUESTS_TOTAL = Counter(
    "knovi_ai_requests_total",
    "Total AI/LLM requests",
    ["operation", "provider", "status"],
)
AI_REQUEST_DURATION = Histogram(
    "knovi_ai_request_duration_seconds",
    "AI/LLM call latency in seconds",
    ["operation", "provider"],
)
AI_TOKENS_TOTAL = Counter(
    "knovi_ai_tokens_total",
    "Total AI tokens consumed",
    ["type"],
)


RAG_RETRIEVAL_DURATION = Histogram(
    "knovi_rag_retrieval_duration_seconds",
    "RAG vector retrieval duration in seconds",
)

RAG_RETRIEVED_CHUNKS = Histogram(
    "knovi_rag_retrieved_chunks",
    "Number of retrieved chunks per RAG question",
    buckets=(0, 1, 2, 3, 4, 6, 8, 10, 20),
)

RAG_RETRIEVAL_SIMILARITY = Histogram(
    "knovi_rag_retrieval_similarity",
    "Similarity scores of retrieved RAG passages",
    buckets=(0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.7, 0.9, 1.0),
)

RAG_CITATION_COUNT = Histogram(
    "knovi_rag_citation_count",
    "Number of supporting citations per RAG response",
    buckets=(0, 1, 2, 3, 4, 6, 8, 10, 20),
)

RAG_QUESTIONS_TOTAL = Counter(
    "knovi_rag_questions_total",
    "Completed RAG questions by context availability",
    ["outcome"],
)

RAG_QUESTIONS_TOTAL.labels(outcome="context_available")
RAG_QUESTIONS_TOTAL.labels(outcome="insufficient_context")

RAG_RESPONSE_DURATION = Histogram(
    "knovi_rag_response_duration_seconds",
    "End-to-end RAG response duration in seconds",
)



class PrometheusMiddleware(BaseHTTPMiddleware):
    """Collect request metrics for Prometheus without breaking routes."""

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path == "/metrics":
            return await call_next(request)

        # Collapse dynamic IDs to prevent cardinality explosion
        parts = path.split("/")
        normalized_parts = []
        for p in parts:
            if len(p) >= 24 or (len(p) == 36 and p.count("-") == 4):
                normalized_parts.append("{id}")
            else:
                normalized_parts.append(p)
        endpoint = "/".join(normalized_parts) or "/"
        method = request.method

        HTTP_ACTIVE_REQUESTS.inc()
        start = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            return response
        finally:
            elapsed = time.perf_counter() - start
            HTTP_ACTIVE_REQUESTS.dec()
            HTTP_REQUESTS_TOTAL.labels(method=method, endpoint=endpoint, status=str(status_code)).inc()
            HTTP_REQUEST_DURATION.labels(method=method, endpoint=endpoint).observe(elapsed)


def metrics_payload() -> bytes:
    return generate_latest()


# Optional Langfuse tracing wrapper
class LangfuseTracer:
    """Safe, optional Langfuse tracer that never blocks execution if unconfigured."""

    def __init__(self) -> None:
        self._client: Optional[Any] = None
        self._initialized = False

    def _ensure_init(self) -> None:
        if self._initialized:
            return
        self._initialized = True
        settings = get_settings()
        if not settings.langfuse_configured:
            return
        try:
            from langfuse import Langfuse

            self._client = Langfuse(
                public_key=settings.LANGFUSE_PUBLIC_KEY,
                secret_key=settings.LANGFUSE_SECRET_KEY,
                host=settings.LANGFUSE_HOST,
            )
            logger.info("Langfuse tracing initialized.")
        except Exception as exc:
            logger.warning("Langfuse initialization failed (disabled): %s", exc)
            self._client = None

    @property
    def active(self) -> bool:
        self._ensure_init()
        return self._client is not None

    def log_generation(
        self,
        name: str,
        model: str,
        prompt: str,
        output: str,
        latency_ms: float,
        user_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        usage: Optional[Dict[str, int]] = None,
        error: Optional[str] = None,
    ) -> None:
        self._ensure_init()
        if not self._client:
            return
        try:
            trace = self._client.trace(
                name=name,
                user_id=user_id,
                metadata={**(metadata or {}), "latency_ms": round(latency_ms, 2)},
            )
            trace.generation(
                name=f"{name}_generation",
                model=model,
                input=prompt[:4000],
                output=output[:4000] if output else "",
                usage=usage or {},
                level="ERROR" if error else "DEFAULT",
                status_message=error,
            )
        except Exception as exc:
            logger.debug("Langfuse trace failed silently: %s", exc)


tracer = LangfuseTracer()

from __future__ import annotations

import asyncio
import logging
import time
from typing import Dict, List, Optional

from app.core.config import get_settings
from app.core.monitoring import (
    AI_REQUEST_DURATION,
    AI_REQUESTS_TOTAL,
    AI_TOKENS_TOTAL,
    tracer,
)

logger = logging.getLogger(__name__)


class GroqLLMClient:
    """Async Groq Cloud API client with concurrency limiting, retries, and observability."""

    def __init__(self) -> None:
        self._semaphore: Optional[asyncio.Semaphore] = None

    def _get_semaphore(self) -> asyncio.Semaphore:
        if self._semaphore is None:
            self._semaphore = asyncio.Semaphore(get_settings().LLM_MAX_CONCURRENCY)
        return self._semaphore

    @property
    def configured(self) -> bool:
        return get_settings().groq_configured

    @property
    def model(self) -> str:
        return get_settings().GROQ_MODEL

    async def chat_completion(
        self,
        messages: List[Dict[str, str]],
        operation: str = "chat",
        temperature: float = 0.2,
        max_tokens: int = 1200,
        json_mode: bool = False,
        user_id: Optional[str] = None,
    ) -> Optional[str]:
        """Run a Groq chat completion. Returns None cleanly when GROQ_API_KEY is unset."""
        settings = get_settings()
        if not settings.groq_configured:
            return None

        from groq import AsyncGroq

        sem = self._get_semaphore()
        last_error: Optional[str] = None
        prompt_preview = messages[-1].get("content", "") if messages else ""

        async with sem:
            client = AsyncGroq(
                api_key=settings.GROQ_API_KEY,
                timeout=float(settings.GROQ_TIMEOUT_SECONDS),
            )
            for attempt in range(1, settings.GROQ_MAX_RETRIES + 1):
                start = time.perf_counter()
                try:
                    kwargs = {
                        "model": settings.GROQ_MODEL,
                        "messages": messages,
                        "temperature": temperature,
                        "max_tokens": max_tokens,
                    }
                    if json_mode:
                        kwargs["response_format"] = {"type": "json_object"}

                    resp = await client.chat.completions.create(**kwargs)
                    latency_s = time.perf_counter() - start
                    content = resp.choices[0].message.content or ""
                    usage = {}
                    if getattr(resp, "usage", None):
                        pt = int(resp.usage.prompt_tokens or 0)
                        ct = int(resp.usage.completion_tokens or 0)
                        AI_TOKENS_TOTAL.labels(type="prompt").inc(pt)
                        AI_TOKENS_TOTAL.labels(type="completion").inc(ct)
                        usage = {"input": pt, "output": ct, "total": pt + ct}

                    AI_REQUESTS_TOTAL.labels(operation=operation, provider="groq", status="success").inc()
                    AI_REQUEST_DURATION.labels(operation=operation, provider="groq").observe(latency_s)
                    tracer.log_generation(
                        name=operation,
                        model=settings.GROQ_MODEL,
                        prompt=prompt_preview,
                        output=content,
                        latency_ms=latency_s * 1000,
                        user_id=user_id,
                        usage=usage,
                    )
                    return content
                except Exception as exc:
                    latency_s = time.perf_counter() - start
                    last_error = str(exc)
                    AI_REQUESTS_TOTAL.labels(operation=operation, provider="groq", status="error").inc()
                    AI_REQUEST_DURATION.labels(operation=operation, provider="groq").observe(latency_s)
                    logger.warning(
                        "Groq %s attempt %d/%d failed: %s",
                        operation,
                        attempt,
                        settings.GROQ_MAX_RETRIES,
                        exc,
                    )
                    if attempt < settings.GROQ_MAX_RETRIES:
                        await asyncio.sleep(min(2 ** attempt, 8))

        tracer.log_generation(
            name=operation,
            model=settings.GROQ_MODEL,
            prompt=prompt_preview,
            output="",
            latency_ms=0.0,
            user_id=user_id,
            error=last_error,
        )
        return None


llm_client = GroqLLMClient()

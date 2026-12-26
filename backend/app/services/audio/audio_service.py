from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)


async def synthesize_speech(
    db: Any,
    user_id: str,
    text: str,
    language: str = "en",
    source_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Synthesize speech to cached MP3 using edge-tts when available; returns clear fallback guidance otherwise."""
    settings = get_settings()
    if settings.TTS_PROVIDER == "disabled":
        return {"available": False, "provider": "disabled", "message": "Server TTS is disabled; use browser speech synthesis."}

    clean = text.strip()[:4500]
    voice = settings.TTS_VOICE_TE if language == "te" else settings.TTS_VOICE_EN
    cache_key = hashlib.sha256(f"{language}:{voice}:{clean}".encode("utf-8")).hexdigest()

    existing = await db.audio_cache.find_one({"user_id": user_id, "cache_key": cache_key})
    if existing and Path(existing["file_path"]).exists():
        return {
            "available": True,
            "audio_id": existing["id"],
            "url": f"/audio/{existing['id']}",
            "language": language,
            "provider": existing.get("provider", "edge_tts"),
            "cached": True,
        }

    audio_id = str(uuid.uuid4())
    out_path = settings.audio_path / f"{audio_id}.mp3"

    try:
        import edge_tts

        communicate = edge_tts.Communicate(clean, voice)
        await communicate.save(str(out_path))
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError("Generated audio file was empty.")

        now = datetime.now(timezone.utc).isoformat()
        await db.audio_cache.insert_one(
            {
                "id": audio_id,
                "user_id": user_id,
                "cache_key": cache_key,
                "source_id": source_id,
                "language": language,
                "voice": voice,
                "provider": "edge_tts",
                "file_path": str(out_path),
                "size_bytes": out_path.stat().st_size,
                "created_at": now,
            }
        )
        return {
            "available": True,
            "audio_id": audio_id,
            "url": f"/audio/{audio_id}",
            "language": language,
            "provider": "edge_tts",
            "cached": False,
        }
    except Exception as exc:
        if out_path.exists():
            try:
                out_path.unlink()
            except OSError:
                pass
        logger.warning("edge-tts synthesis unavailable (%s). Client should use Web Speech API.", exc)
        return {
            "available": False,
            "provider": "browser_fallback",
            "message": "Server-side neural TTS is unavailable right now. Playing via browser speech synthesis.",
            "detail": str(exc),
        }


async def transcribe_audio(file_bytes: bytes, filename: str, language: Optional[str] = None) -> Dict[str, Any]:
    """Transcribe uploaded audio using Groq Whisper API when GROQ_API_KEY is configured."""
    settings = get_settings()
    if not settings.groq_configured:
        return {
            "available": False,
            "provider": "unconfigured",
            "message": "GROQ_API_KEY is not configured for server-side Whisper transcription. Use the browser microphone (Web Speech API) or set GROQ_API_KEY in backend/.env.",
        }

    from groq import AsyncGroq

    client = AsyncGroq(api_key=settings.GROQ_API_KEY, timeout=45.0)
    kwargs: Dict[str, Any] = {
        "file": (filename or "recording.webm", file_bytes),
        "model": settings.GROQ_WHISPER_MODEL,
        "response_format": "json",
    }
    if language in ("en", "te"):
        kwargs["language"] = language

    transcription = await client.audio.transcriptions.create(**kwargs)
    return {
        "available": True,
        "provider": f"groq/{settings.GROQ_WHISPER_MODEL}",
        "text": (getattr(transcription, "text", "") or "").strip(),
    }

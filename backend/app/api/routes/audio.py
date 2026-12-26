from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse

from app.core.security import get_current_user
from app.database.connection import get_db
from app.schemas.models import AudioSynthesizeRequest
from app.services.audio.audio_service import synthesize_speech, transcribe_audio

router = APIRouter(prefix="/audio", tags=["Audio & Voice"])


@router.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    language: Optional[str] = Form(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty audio file.")
    if len(data) > 15 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Audio file exceeds 15 MB limit.")
    result = await transcribe_audio(data, file.filename or "audio.webm", language)
    if not result.get("available"):
        raise HTTPException(status_code=503, detail=result)
    return result


@router.post("/synthesize")
async def synthesize(
    payload: AudioSynthesizeRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    return await synthesize_speech(
        db=db,
        user_id=current_user["id"],
        text=payload.text,
        language=payload.language,
        source_id=payload.source_id,
    )


@router.get("/{audio_id}")
async def stream_audio(
    audio_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    row = await db.audio_cache.find_one({"id": audio_id, "user_id": current_user["id"]})
    if not row:
        raise HTTPException(status_code=404, detail="Audio clip not found.")
    path = Path(row["file_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="Audio file missing on disk.")
    return FileResponse(str(path), media_type="audio/mpeg", filename=f"{audio_id}.mp3")

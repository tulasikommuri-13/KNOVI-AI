from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, Request

from app.core.config import get_settings
from app.core.rate_limiter import limiter
from app.core.security import get_current_user
from app.database.connection import get_db
from app.schemas.models import FlashcardsRequest, QuizRequest
from app.services.study.study_service import generate_flashcards, generate_quiz

router = APIRouter(prefix="/api/study", tags=["Study (Flashcards & Quiz)"])


@router.post("/flashcards")
@limiter.limit(get_settings().RATE_LIMIT_AI)
async def create_flashcards(
    request: Request,
    payload: FlashcardsRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    return await generate_flashcards(
        db=db,
        user_id=current_user["id"],
        document_ids=payload.document_ids,
        topic=payload.topic,
        count=payload.count,
    )


@router.post("/quiz")
@limiter.limit(get_settings().RATE_LIMIT_AI)
async def create_quiz(
    request: Request,
    payload: QuizRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    return await generate_quiz(
        db=db,
        user_id=current_user["id"],
        document_ids=payload.document_ids,
        topic=payload.topic,
        question_count=payload.question_count,
    )

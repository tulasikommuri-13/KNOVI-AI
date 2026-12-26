from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request

from app.core.config import get_settings
from app.core.rate_limiter import limiter
from app.core.security import get_current_user
from app.database.connection import get_db
from app.schemas.models import ChatRequest
from app.services.rag.rag_service import answer_rag_question

router = APIRouter(prefix="/chat", tags=["RAG Assistant"])


@router.post("")
@limiter.limit(get_settings().RATE_LIMIT_AI)
async def chat(
    request: Request,
    payload: ChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    return await answer_rag_question(
        db=db,
        user_id=current_user["id"],
        question=payload.message,
        conversation_id=payload.conversation_id,
        document_ids=payload.document_ids,
        top_k=payload.top_k,
    )


@router.get("/history")
async def list_conversations(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    convs = (
        await db.conversations.find({"user_id": current_user["id"]})
        .sort("updated_at", -1)
        .to_list(length=100)
    )
    for c in convs:
        c.pop("_id", None)
    return {"conversations": convs}


@router.get("/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    conv = await db.conversations.find_one({"id": conversation_id, "user_id": user_id})
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    conv.pop("_id", None)
    messages = (
        await db.chat_messages.find({"user_id": user_id, "conversation_id": conversation_id})
        .sort("created_at", 1)
        .to_list(length=500)
    )
    for m in messages:
        m.pop("_id", None)
    return {"conversation": conv, "messages": messages}


@router.post("/{conversation_id}/messages")
@limiter.limit(get_settings().RATE_LIMIT_AI)
async def send_message_in_conversation(
    request: Request,
    conversation_id: str,
    payload: ChatRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    return await answer_rag_question(
        db=db,
        user_id=current_user["id"],
        question=payload.message,
        conversation_id=conversation_id,
        document_ids=payload.document_ids,
        top_k=payload.top_k,
    )


@router.delete("/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    await db.chat_messages.delete_many({"user_id": user_id, "conversation_id": conversation_id})
    res = await db.conversations.delete_one({"id": conversation_id, "user_id": user_id})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return {"deleted": True, "id": conversation_id}

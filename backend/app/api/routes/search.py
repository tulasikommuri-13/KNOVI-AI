from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends

from app.core.security import get_current_user
from app.database.connection import get_db
from app.schemas.models import SemanticSearchRequest
from app.services.search.search_service import semantic_search

router = APIRouter(prefix="/search", tags=["Semantic Search"])


@router.post("/semantic")
async def search_semantic(
    payload: SemanticSearchRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    return await semantic_search(
        db=db,
        user_id=current_user["id"],
        query=payload.query,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
        file_types=payload.file_types,
        min_score=payload.min_score,
    )


@router.get("/history")
async def get_search_history(
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    items = (
        await db.search_history.find({"user_id": current_user["id"]})
        .sort("created_at", -1)
        .limit(20)
        .to_list(length=20)
    )
    for item in items:
        item.pop("_id", None)
    return {"history": items}

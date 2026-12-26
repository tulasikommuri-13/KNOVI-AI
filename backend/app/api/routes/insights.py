from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException

from app.core.security import get_current_user
from app.database.connection import get_db
from app.schemas.models import SummaryGenerateRequest
from app.services.insights.insights_service import (
    compute_user_insights,
    generate_and_cache_summary,
)

router = APIRouter(tags=["Insights & Summaries"])


@router.get("/insights")
async def get_insights(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = await get_db()
    return await compute_user_insights(db, current_user["id"])


@router.post("/insights/summaries")
async def create_summary(
    payload: SummaryGenerateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    try:
        return await generate_and_cache_summary(
            db=db,
            user_id=current_user["id"],
            summary_type=payload.summary_type,
            target_id=payload.target_id,
            topic=payload.topic,
            document_ids=payload.document_ids,
            force_regenerate=payload.force_regenerate,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/summaries")
async def list_summaries(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = await get_db()
    rows = (
        await db.summaries.find({"user_id": current_user["id"]})
        .sort("updated_at", -1)
        .to_list(length=100)
    )
    for r in rows:
        r.pop("_id", None)
    return {"summaries": rows, "total": len(rows)}


@router.get("/summaries/{summary_id}")
async def get_summary(
    summary_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    row = await db.summaries.find_one({"id": summary_id, "user_id": current_user["id"]})
    if not row:
        raise HTTPException(status_code=404, detail="Summary not found.")
    row.pop("_id", None)
    return row

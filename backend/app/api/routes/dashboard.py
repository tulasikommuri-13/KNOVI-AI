from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends

from app.core.config import get_settings
from app.core.monitoring import tracer
from app.core.security import get_current_user
from app.database.connection import db_manager, get_db
from app.services.embeddings.vector_store import vector_store
from app.services.llm_client import llm_client
from app.tasks.celery_app import dispatcher

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/stats")
async def dashboard_stats(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = await get_db()
    user_id = current_user["id"]

    docs = await db.documents.find({"user_id": user_id}).sort("created_at", -1).to_list(length=500)
    entities = await db.entities.find({"user_id": user_id}).to_list(length=5000)
    rels = await db.relationships.find({"user_id": user_id}).sort("created_at", -1).to_list(length=5000)
    convs = await db.conversations.count_documents({"user_id": user_id})
    summaries = await db.summaries.count_documents({"user_id": user_id})

    cross_doc_concepts = sum(1 for e in entities if len(e.get("source_document_ids") or []) >= 2)
    status_counts: Dict[str, int] = {}
    for d in docs:
        st = d.get("status", "Uploaded")
        status_counts[st] = status_counts.get(st, 0) + 1

    recent_docs = []
    for d in docs[:6]:
        recent_docs.append(
            {
                "id": d["id"],
                "original_filename": d["original_filename"],
                "file_type": d["file_type"],
                "file_size": d["file_size"],
                "status": d["status"],
                "progress": d.get("progress", 0),
                "entity_count": d.get("entity_count", 0),
                "relationship_count": d.get("relationship_count", 0),
                "updated_at": d["updated_at"],
            }
        )

    recent_connections = []
    for r in rels[:8]:
        recent_connections.append(
            {
                "id": r["id"],
                "source_name": r.get("source_entity_name", ""),
                "target_name": r.get("target_entity_name", ""),
                "relationship_type": r.get("relationship_type", "related_to"),
                "source_document_name": r.get("source_document_name", ""),
                "page_number": r.get("page_number"),
            }
        )

    settings = get_settings()
    return {
        "totals": {
            "documents": len(docs),
            "completed_documents": status_counts.get("Completed", 0),
            "entities": len(entities),
            "relationships": len(rels),
            "connected_concepts": cross_doc_concepts,
            "conversations": convs,
            "summaries": summaries,
        },
        "document_status_breakdown": status_counts,
        "recent_documents": recent_docs,
        "recent_connections": recent_connections,
        "system_health": {
            "database": await db_manager.status(),
            "queue_mode": dispatcher.mode,
            "active_jobs": dispatcher.active_count,
            "embeddings": vector_store.status(),
            "llm": {
                "provider": "groq" if llm_client.configured else "local_extractive_fallback",
                "model": llm_client.model if llm_client.configured else None,
                "configured": llm_client.configured,
            },
            "langfuse_active": tracer.active,
            "redis_configured": settings.redis_configured,
        },
    }


@router.get("/activity")
async def dashboard_activity(current_user: Dict[str, Any] = Depends(get_current_user)):
    db = await get_db()
    logs = (
        await db.activity_logs.find({"user_id": current_user["id"]})
        .sort("created_at", -1)
        .limit(25)
        .to_list(length=25)
    )
    for row in logs:
        row.pop("_id", None)
    return {"activity": logs}

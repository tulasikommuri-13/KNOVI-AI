from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.security import get_current_user
from app.database.connection import get_db
from app.schemas.models import (
    MergeEntitiesRequest,
    NodeCreateRequest,
    NodeUpdateRequest,
    RelationshipCreateRequest,
    RelationshipUpdateRequest,
)
from app.services.knowledge_graph.extractor import normalize_entity_name
from app.services.knowledge_graph.graph_service import (
    CATEGORY_COLORS,
    build_user_graph,
    find_shortest_path,
    get_node_details,
)

router = APIRouter(prefix="/graph", tags=["Knowledge Graph"])


@router.get("")
async def get_graph(
    category: Optional[str] = Query(default=None),
    document_id: Optional[str] = Query(default=None),
    document_ids: Optional[str] = Query(default=None, description="Comma-separated document IDs"),
    search: Optional[str] = Query(default=None),
    origin: Optional[str] = Query(default=None),
    limit_nodes: int = Query(default=250, ge=10, le=1000),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    parsed_doc_ids = (
        [d.strip() for d in document_ids.split(",") if d.strip()]
        if document_ids
        else None
    )
    return await build_user_graph(
        db=db,
        user_id=current_user["id"],
        category=category,
        document_id=document_id,
        document_ids=parsed_doc_ids,
        search=search,
        origin=origin,
        limit_nodes=limit_nodes,
    )


@router.get("/path")
async def get_path(
    source_id: str = Query(...),
    target_id: str = Query(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    return await find_shortest_path(db, current_user["id"], source_id, target_id)


@router.get("/nodes/{node_id}")
async def read_node(
    node_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    details = await get_node_details(db, current_user["id"], node_id)
    if not details:
        raise HTTPException(status_code=404, detail="Entity node not found.")
    return details


@router.post("/nodes", status_code=status.HTTP_201_CREATED)
async def create_node(
    payload: NodeCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    norm = normalize_entity_name(payload.name)
    if not norm:
        raise HTTPException(status_code=400, detail="Entity name is invalid.")

    existing = await db.entities.find_one({"user_id": user_id, "normalized_name": norm})
    if existing:
        raise HTTPException(status_code=409, detail="An entity with this name already exists.")

    now = datetime.now(timezone.utc).isoformat()
    doc_ids = [payload.source_document_id] if payload.source_document_id else []
    ent = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "name": payload.name.strip(),
        "normalized_name": norm,
        "category": payload.category,
        "description": payload.description.strip(),
        "tags": [t.strip() for t in payload.tags if t.strip()],
        "confidence": 1.0,
        "origin": "user_created",
        "source_document_ids": doc_ids,
        "source_chunk_ids": [],
        "supporting_passages": [],
        "created_at": now,
        "updated_at": now,
    }
    await db.entities.insert_one(ent)
    ent.pop("_id", None)
    ent["color"] = CATEGORY_COLORS.get(ent["category"], "#D4B475")
    return ent


@router.put("/nodes/{node_id}")
async def update_node(
    node_id: str,
    payload: NodeUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    ent = await db.entities.find_one({"id": node_id, "user_id": user_id})
    if not ent:
        raise HTTPException(status_code=404, detail="Entity node not found.")

    updates: Dict[str, Any] = {"updated_at": datetime.now(timezone.utc).isoformat()}
    if payload.name is not None:
        updates["name"] = payload.name.strip()
        updates["normalized_name"] = normalize_entity_name(payload.name)
    if payload.category is not None:
        updates["category"] = payload.category
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    if payload.tags is not None:
        updates["tags"] = [t.strip() for t in payload.tags if t.strip()]

    await db.entities.update_one({"id": node_id, "user_id": user_id}, {"$set": updates})
    if payload.name is not None:
        await db.relationships.update_many(
            {"user_id": user_id, "source_entity_id": node_id},
            {"$set": {"source_entity_name": payload.name.strip()}},
        )
        await db.relationships.update_many(
            {"user_id": user_id, "target_entity_id": node_id},
            {"$set": {"target_entity_name": payload.name.strip()}},
        )

    updated = await db.entities.find_one({"id": node_id, "user_id": user_id})
    updated.pop("_id", None)
    updated["color"] = CATEGORY_COLORS.get(updated.get("category", "Keyword"), "#D4B475")
    return updated


@router.delete("/nodes/{node_id}")
async def delete_node(
    node_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    ent = await db.entities.find_one({"id": node_id, "user_id": user_id})
    if not ent:
        raise HTTPException(status_code=404, detail="Entity node not found.")

    await db.relationships.delete_many(
        {
            "user_id": user_id,
            "$or": [{"source_entity_id": node_id}, {"target_entity_id": node_id}],
        }
    )
    await db.entities.delete_one({"id": node_id, "user_id": user_id})
    return {"deleted": True, "id": node_id}


@router.post("/relationships", status_code=status.HTTP_201_CREATED)
async def create_relationship(
    payload: RelationshipCreateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    if payload.source_entity_id == payload.target_entity_id:
        raise HTTPException(status_code=400, detail="Source and target entities must be different.")

    src = await db.entities.find_one({"id": payload.source_entity_id, "user_id": user_id})
    tgt = await db.entities.find_one({"id": payload.target_entity_id, "user_id": user_id})
    if not src or not tgt:
        raise HTTPException(status_code=404, detail="Source or target entity not found.")

    now = datetime.now(timezone.utc).isoformat()
    rel = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "source_entity_id": src["id"],
        "source_entity_name": src["name"],
        "target_entity_id": tgt["id"],
        "target_entity_name": tgt["name"],
        "relationship_type": payload.relationship_type.lower().replace(" ", "_"),
        "description": payload.description.strip() or f"{src['name']} {payload.relationship_type.replace('_', ' ')} {tgt['name']}",
        "confidence": payload.confidence,
        "origin": "user_created",
        "source_document_id": None,
        "source_document_name": "Manual entry",
        "source_chunk_id": None,
        "page_number": None,
        "supporting_passage": "",
        "created_at": now,
        "updated_at": now,
    }
    await db.relationships.insert_one(rel)
    rel.pop("_id", None)
    return rel


@router.put("/relationships/{relationship_id}")
async def update_relationship(
    relationship_id: str,
    payload: RelationshipUpdateRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    rel = await db.relationships.find_one({"id": relationship_id, "user_id": user_id})
    if not rel:
        raise HTTPException(status_code=404, detail="Relationship not found.")

    updates: Dict[str, Any] = {"updated_at": datetime.now(timezone.utc).isoformat()}
    if payload.relationship_type is not None:
        updates["relationship_type"] = payload.relationship_type.lower().replace(" ", "_")
    if payload.description is not None:
        updates["description"] = payload.description.strip()
    if payload.confidence is not None:
        updates["confidence"] = payload.confidence

    await db.relationships.update_one({"id": relationship_id, "user_id": user_id}, {"$set": updates})
    updated = await db.relationships.find_one({"id": relationship_id, "user_id": user_id})
    updated.pop("_id", None)
    return updated


@router.delete("/relationships/{relationship_id}")
async def delete_relationship(
    relationship_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    res = await db.relationships.delete_one({"id": relationship_id, "user_id": current_user["id"]})
    if res.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Relationship not found.")
    return {"deleted": True, "id": relationship_id}


@router.post("/merge")
async def merge_entities(
    payload: MergeEntitiesRequest,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    if payload.source_entity_id == payload.target_entity_id:
        raise HTTPException(status_code=400, detail="Select two different entities to merge.")

    src = await db.entities.find_one({"id": payload.source_entity_id, "user_id": user_id})
    tgt = await db.entities.find_one({"id": payload.target_entity_id, "user_id": user_id})
    if not src or not tgt:
        raise HTTPException(status_code=404, detail="One or both entities were not found.")

    merged_name = (payload.merged_name or tgt["name"]).strip()
    merged_desc = (payload.merged_description or tgt.get("description") or src.get("description") or "").strip()
    doc_ids = list(dict.fromkeys((tgt.get("source_document_ids") or []) + (src.get("source_document_ids") or [])))
    chunk_ids = list(dict.fromkeys((tgt.get("source_chunk_ids") or []) + (src.get("source_chunk_ids") or [])))
    tags = list(dict.fromkeys((tgt.get("tags") or []) + (src.get("tags") or [])))
    seen_chunks = set()
    passages = []
    for p in (tgt.get("supporting_passages") or []) + (src.get("supporting_passages") or []):
        cid = p.get("chunk_id") or p.get("passage", "")[:40]
        if cid not in seen_chunks:
            seen_chunks.add(cid)
            passages.append(p)

    now = datetime.now(timezone.utc).isoformat()
    await db.entities.update_one(
        {"id": tgt["id"], "user_id": user_id},
        {
            "$set": {
                "name": merged_name,
                "normalized_name": normalize_entity_name(merged_name),
                "description": merged_desc,
                "source_document_ids": doc_ids,
                "source_chunk_ids": chunk_ids,
                "tags": tags,
                "supporting_passages": passages[:20],
                "updated_at": now,
            }
        },
    )

    # Repoint relationships from source -> target
    await db.relationships.update_many(
        {"user_id": user_id, "source_entity_id": src["id"]},
        {"$set": {"source_entity_id": tgt["id"], "source_entity_name": merged_name}},
    )
    await db.relationships.update_many(
        {"user_id": user_id, "target_entity_id": src["id"]},
        {"$set": {"target_entity_id": tgt["id"], "target_entity_name": merged_name}},
    )
    # Remove self-loops created by merging
    rels = await db.relationships.find({"user_id": user_id, "source_entity_id": tgt["id"], "target_entity_id": tgt["id"]}).to_list(length=500)
    for r in rels:
        await db.relationships.delete_one({"id": r["id"], "user_id": user_id})

    # Delete source entity
    await db.entities.delete_one({"id": src["id"], "user_id": user_id})

    updated = await db.entities.find_one({"id": tgt["id"], "user_id": user_id})
    updated.pop("_id", None)
    return {"merged": True, "entity": updated, "removed_id": src["id"]}


@router.get("/{graph_id}")
async def get_graph_by_id(
    graph_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    meta = await db.knowledge_graphs.find_one({"id": graph_id, "user_id": current_user["id"]})
    if not meta:
        raise HTTPException(status_code=404, detail="Knowledge graph not found.")
    meta.pop("_id", None)
    graph = await build_user_graph(db=db, user_id=current_user["id"])
    return {"metadata": meta, **graph}

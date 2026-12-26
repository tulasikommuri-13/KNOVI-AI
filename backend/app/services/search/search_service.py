from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.services.embeddings.vector_store import vector_store


async def semantic_search(
    db: Any,
    user_id: str,
    query: str,
    top_k: int = 8,
    document_ids: Optional[List[str]] = None,
    file_types: Optional[List[str]] = None,
    min_score: float = 0.05,
    save_history: bool = True,
) -> Dict[str, Any]:
    """Perform user-isolated semantic vector search over indexed chunks."""
    # Optional file type filter -> resolve allowed document IDs for this user
    allowed_doc_ids = set(document_ids) if document_ids else None
    user_docs = await db.documents.find({"user_id": user_id}).to_list(length=500)
    doc_map = {d["id"]: d for d in user_docs}

    if file_types:
        ft_set = {ft.lower().lstrip(".") for ft in file_types}
        ft_docs = {d["id"] for d in user_docs if d.get("file_type", "").lower() in ft_set}
        allowed_doc_ids = (allowed_doc_ids & ft_docs) if allowed_doc_ids is not None else ft_docs

    if allowed_doc_ids is not None and not allowed_doc_ids:
        return {
            "query": query,
            "results": [],
            "total": 0,
            "provider": vector_store.status()["provider"],
        }

    raw_hits = await vector_store.search(
        user_id=user_id,
        query=query,
        top_k=top_k,
        document_ids=list(allowed_doc_ids) if allowed_doc_ids is not None else None,
        min_score=min_score,
    )

    results: List[Dict[str, Any]] = []
    for hit in raw_hits:
        doc = doc_map.get(hit["document_id"])
        if not doc:
            continue
        results.append(
            {
                "chunk_id": hit["chunk_id"],
                "document_id": hit["document_id"],
                "document_name": doc.get("original_filename") or hit.get("document_name"),
                "file_type": doc.get("file_type", "txt"),
                "page_number": hit.get("page_number", 1),
                "section": hit.get("section", ""),
                "passage": hit["text"],
                "score": hit["score"],
            }
        )

    if save_history:
        await db.search_history.insert_one(
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "query": query,
                "result_count": len(results),
                "top_score": results[0]["score"] if results else 0.0,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )

    return {
        "query": query,
        "results": results,
        "total": len(results),
        "provider": vector_store.status()["provider"],
    }

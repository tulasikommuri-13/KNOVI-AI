from __future__ import annotations

import uuid
from collections import Counter, deque
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

CATEGORY_COLORS = {
    "Person": "#E5C158",
    "Organization": "#F4A261",
    "Company": "#F4A261",
    "Technology": "#2EC4B6",
    "Research Topic": "#8B7CF6",
    "Scientific Concept": "#A78BFA",
    "Project": "#58B6B2",
    "Location": "#E05A47",
    "Event": "#EC4899",
    "Product": "#38BDF8",
    "Keyword": "#D4B475",
}


async def build_user_graph(
    db: Any,
    user_id: str,
    category: Optional[str] = None,
    document_id: Optional[str] = None,
    document_ids: Optional[List[str]] = None,
    search: Optional[str] = None,
    origin: Optional[str] = None,
    limit_nodes: int = 300,
) -> Dict[str, Any]:
    """Return nodes, edges, and real statistics for the user's knowledge graph."""
    entities = await db.entities.find({"user_id": user_id}).to_list(length=5000)
    relationships = await db.relationships.find({"user_id": user_id}).to_list(length=10000)

    # Strict document scoping set
    scoped_doc_ids = set(d for d in (document_ids or []) if d)
    if document_id:
        scoped_doc_ids.add(document_id)

    # Filter nodes belonging to selected documents (when scoped)
    doc_scoped_entities = []
    for e in entities:
        e_docs = set(e.get("source_document_ids") or [])
        if scoped_doc_ids and not (e_docs & scoped_doc_ids):
            continue
        doc_scoped_entities.append(e)

    # Filter relationships strictly to scoped documents when scoped
    doc_scoped_node_ids = {e["id"] for e in doc_scoped_entities}
    doc_scoped_rels = []
    for r in relationships:
        if r["source_entity_id"] not in doc_scoped_node_ids or r["target_entity_id"] not in doc_scoped_node_ids:
            continue
        if scoped_doc_ids:
            r_doc = r.get("source_document_id")
            if r_doc and r_doc not in scoped_doc_ids:
                continue
        doc_scoped_rels.append(r)

    # Apply secondary filters (category, origin, search)
    filtered = []
    for e in doc_scoped_entities:
        if category and e.get("category") != category:
            continue
        if origin and e.get("origin") != origin:
            continue
        if search:
            q = search.lower()
            if (
                q not in e.get("name", "").lower()
                and q not in e.get("description", "").lower()
                and not any(q in t.lower() for t in (e.get("tags") or []))
            ):
                continue
        filtered.append(e)

    # Rank by degree centrality within scoped graph so most connected concepts stay visible
    degree = Counter()
    for r in doc_scoped_rels:
        degree[r["source_entity_id"]] += 1
        degree[r["target_entity_id"]] += 1

    filtered.sort(key=lambda e: (degree.get(e["id"], 0), len(e.get("source_document_ids") or [])), reverse=True)
    filtered = filtered[:limit_nodes]
    node_ids = {e["id"] for e in filtered}

    edges = [
        {
            "id": r["id"],
            "source": r["source_entity_id"],
            "target": r["target_entity_id"],
            "relationship_type": r["relationship_type"],
            "label": r["relationship_type"].replace("_", " "),
            "description": r.get("description", ""),
            "confidence": r.get("confidence", 0.7),
            "origin": r.get("origin", "ai_extracted"),
            "source_document_id": r.get("source_document_id"),
            "source_document_name": r.get("source_document_name"),
            "source_chunk_id": r.get("source_chunk_id"),
            "page_number": r.get("page_number"),
            "section": r.get("section"),
            "supporting_passage": r.get("supporting_passage"),
        }
        for r in doc_scoped_rels
        if r["source_entity_id"] in node_ids and r["target_entity_id"] in node_ids
    ]

    nodes = []
    for e in filtered:
        e_docs = e.get("source_document_ids") or []
        passages = e.get("supporting_passages") or []
        if scoped_doc_ids:
            visible_docs = [d for d in e_docs if d in scoped_doc_ids]
            visible_passages = [p for p in passages if p.get("document_id") in scoped_doc_ids]
        else:
            visible_docs = e_docs
            visible_passages = passages
        nodes.append(
            {
                "id": e["id"],
                "name": e["name"],
                "category": e.get("category", "Keyword"),
                "color": CATEGORY_COLORS.get(e.get("category", "Keyword"), "#D4B475"),
                "description": e.get("description", ""),
                "tags": e.get("tags", []),
                "confidence": e.get("confidence", 0.7),
                "origin": e.get("origin", "ai_extracted"),
                "degree": degree.get(e["id"], 0),
                "document_count": len(visible_docs),
                "source_document_ids": visible_docs,
                "supporting_passages": visible_passages[:3],
            }
        )

    category_counts = Counter(e.get("category", "Keyword") for e in doc_scoped_entities)
    cross_doc_entities = sum(
        1
        for e in doc_scoped_entities
        if len(
            [d for d in (e.get("source_document_ids") or []) if not scoped_doc_ids or d in scoped_doc_ids]
        )
        >= 2
    )

    return {
        "nodes": nodes,
        "edges": edges,
        "scoped_document_ids": sorted(scoped_doc_ids),
        "stats": {
            "total_nodes": len(doc_scoped_entities),
            "displayed_nodes": len(nodes),
            "total_edges": len(doc_scoped_rels),
            "displayed_edges": len(edges),
            "cross_document_entities": cross_doc_entities,
            "user_created_nodes": sum(1 for e in doc_scoped_entities if e.get("origin") == "user_created"),
            "categories": dict(category_counts.most_common()),
        },
        "category_colors": CATEGORY_COLORS,
    }


async def get_node_details(db: Any, user_id: str, node_id: str) -> Optional[Dict[str, Any]]:
    entity = await db.entities.find_one({"id": node_id, "user_id": user_id})
    if not entity:
        return None
    entity.pop("_id", None)

    incoming_raw = await db.relationships.find(
        {"user_id": user_id, "target_entity_id": node_id}
    ).to_list(length=500)
    outgoing_raw = await db.relationships.find(
        {"user_id": user_id, "source_entity_id": node_id}
    ).to_list(length=500)

    neighbor_ids = {
        r["source_entity_id"] for r in incoming_raw
    } | {
        r["target_entity_id"] for r in outgoing_raw
    }
    neighbors = []
    if neighbor_ids:
        all_n = await db.entities.find({"user_id": user_id, "id": {"$in": list(neighbor_ids)}}).to_list(length=500)
        for n in all_n:
            neighbors.append(
                {
                    "id": n["id"],
                    "name": n["name"],
                    "category": n.get("category", "Keyword"),
                    "color": CATEGORY_COLORS.get(n.get("category", "Keyword"), "#D4B475"),
                }
            )

    doc_ids = entity.get("source_document_ids") or []
    docs = []
    if doc_ids:
        raw_docs = await db.documents.find({"user_id": user_id, "id": {"$in": doc_ids}}).to_list(length=100)
        for d in raw_docs:
            docs.append(
                {
                    "id": d["id"],
                    "original_filename": d.get("original_filename"),
                    "file_type": d.get("file_type"),
                    "page_count": d.get("page_count", 0),
                }
            )

    def _fmt_rel(r: Dict[str, Any]) -> Dict[str, Any]:
        r.pop("_id", None)
        return r

    return {
        "node": {
            **entity,
            "color": CATEGORY_COLORS.get(entity.get("category", "Keyword"), "#D4B475"),
        },
        "incoming_relationships": [_fmt_rel(r) for r in incoming_raw],
        "outgoing_relationships": [_fmt_rel(r) for r in outgoing_raw],
        "connected_entities": neighbors,
        "connected_documents": docs,
    }


async def find_shortest_path(
    db: Any, user_id: str, source_id: str, target_id: str
) -> Dict[str, Any]:
    """BFS shortest path between two entities in the user's knowledge graph."""
    if source_id == target_id:
        return {"found": True, "node_ids": [source_id], "edge_ids": []}

    rels = await db.relationships.find({"user_id": user_id}).to_list(length=10000)
    adj: Dict[str, List[tuple[str, str]]] = {}
    for r in rels:
        s, t, eid = r["source_entity_id"], r["target_entity_id"], r["id"]
        adj.setdefault(s, []).append((t, eid))
        adj.setdefault(t, []).append((s, eid))

    visited = {source_id}
    queue = deque([(source_id, [source_id], [])])
    while queue:
        cur, path_nodes, path_edges = queue.popleft()
        for nxt, eid in adj.get(cur, []):
            if nxt in visited:
                continue
            if nxt == target_id:
                return {
                    "found": True,
                    "node_ids": path_nodes + [nxt],
                    "edge_ids": path_edges + [eid],
                }
            visited.add(nxt)
            queue.append((nxt, path_nodes + [nxt], path_edges + [eid]))

    return {"found": False, "node_ids": [], "edge_ids": []}


async def cleanup_document_graph_refs(db: Any, user_id: str, document_id: str) -> None:
    """Remove references to a deleted document from AI-extracted entities & relationships."""
    # Delete relationships anchored to this document
    await db.relationships.delete_many(
        {"user_id": user_id, "source_document_id": document_id, "origin": "ai_extracted"}
    )
    # Remove document references from entities; delete orphaned AI-extracted entities
    entities = await db.entities.find({"user_id": user_id}).to_list(length=5000)
    for ent in entities:
        doc_ids = ent.get("source_document_ids") or []
        if document_id not in doc_ids:
            continue
        new_doc_ids = [d for d in doc_ids if d != document_id]
        new_passages = [
            p for p in (ent.get("supporting_passages") or []) if p.get("document_id") != document_id
        ]
        if not new_doc_ids and ent.get("origin") == "ai_extracted":
            await db.relationships.delete_many(
                {
                    "user_id": user_id,
                    "$or": [
                        {"source_entity_id": ent["id"]},
                        {"target_entity_id": ent["id"]},
                    ],
                }
            )
            await db.entities.delete_one({"id": ent["id"], "user_id": user_id})
        else:
            await db.entities.update_one(
                {"id": ent["id"], "user_id": user_id},
                {
                    "$set": {
                        "source_document_ids": new_doc_ids,
                        "supporting_passages": new_passages,
                        "updated_at": datetime.now(timezone.utc).isoformat(),
                    }
                },
            )

from __future__ import annotations

import re
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import numpy as np

from app.services.embeddings.vector_store import vector_store
from app.services.llm_client import llm_client


def _local_extractive_summary(chunks: List[Dict[str, Any]], label: str) -> str:
    """Create a grounded extractive summary from chunks when Groq is not configured."""
    if not chunks:
        return f"No text passages are currently available for {label}."

    # Rank sentences by keyword density across the provided chunks
    all_text = " ".join(c.get("text", "") for c in chunks)
    stop = {
        "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
        "have", "has", "had", "not", "but", "what", "all", "can", "will", "into",
        "its", "their", "they", "them", "been", "being", "about", "which", "when",
        "where", "who", "how", "more", "some", "such", "only", "also", "than", "then",
        "there", "these", "those", "very", "each", "other", "may", "used", "using",
    }
    words = [w for w in re.findall(r"[a-z]{4,}", all_text.lower()) if w not in stop]
    freq = Counter(words)

    scored: List[tuple[float, str, str]] = []
    seen = set()
    for c in chunks[:30]:
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", c.get("text", "")) if 35 <= len(s.strip()) <= 360]
        for s in sents:
            key = s.lower()[:70]
            if key in seen:
                continue
            seen.add(key)
            s_words = [w for w in re.findall(r"[a-z]{4,}", s.lower()) if w not in stop]
            if not s_words:
                continue
            score = sum(freq.get(w, 0) for w in set(s_words)) / (len(s_words) ** 0.45)
            ref = f"{c.get('document_name', 'doc')} (p.{c.get('page_number', 1)})"
            scored.append((score, s, ref))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_bullets = [f"- {s} _{ref}_" for _, s, ref in scored[:5]]
    top_keywords = ", ".join(w for w, _ in freq.most_common(8))

    return (
        f"### Summary: {label}\n\n"
        + ("\n".join(top_bullets) if top_bullets else f"- {chunks[0]['text'][:320]}")
        + (f"\n\n**Top terms:** {top_keywords}" if top_keywords else "")
        + "\n\n_Generated via local extractive summarization (`GROQ_API_KEY` not configured)._"
    )


async def generate_and_cache_summary(
    db: Any,
    user_id: str,
    summary_type: str = "document",
    target_id: Optional[str] = None,
    topic: Optional[str] = None,
    document_ids: Optional[List[str]] = None,
    force_regenerate: bool = False,
) -> Dict[str, Any]:
    """Generate a summary and persist it. Reuses existing summary unless force_regenerate=True."""
    effective_target = target_id or topic or ("all" if summary_type == "cross_document" else "")

    if not force_regenerate:
        existing = await db.summaries.find_one(
            {
                "user_id": user_id,
                "summary_type": summary_type,
                "target_id": effective_target,
            }
        )
        if existing:
            existing.pop("_id", None)
            existing["cached"] = True
            return existing

    # Gather relevant chunks
    chunks: List[Dict[str, Any]] = []
    source_docs: List[Dict[str, Any]] = []
    title = "Knowledge Base Summary"

    if summary_type == "document":
        doc = await db.documents.find_one({"id": target_id, "user_id": user_id})
        if not doc:
            raise ValueError("Document not found.")
        title = f"Summary: {doc['original_filename']}"
        source_docs = [{"id": doc["id"], "name": doc["original_filename"]}]
        chunks = (
            await db.document_chunks.find({"user_id": user_id, "document_id": target_id})
            .sort("chunk_index", 1)
            .to_list(length=40)
        )
    elif summary_type == "topic":
        topic_query = (topic or target_id or "").strip()
        if not topic_query:
            raise ValueError("Topic is required for topic summaries.")
        title = f"Topic Summary: {topic_query}"
        hits = await vector_store.search(user_id=user_id, query=topic_query, top_k=12)
        chunks = [
            {
                "text": h["text"],
                "document_id": h["document_id"],
                "document_name": h.get("document_name", "document"),
                "page_number": h.get("page_number", 1),
            }
            for h in hits
        ]
        seen_d = {}
        for c in chunks:
            seen_d[c["document_id"]] = c["document_name"]
        source_docs = [{"id": k, "name": v} for k, v in seen_d.items()]
    else:
        # Cross-document summary
        flt: Dict[str, Any] = {"user_id": user_id, "status": "Completed"}
        if document_ids:
            flt["id"] = {"$in": document_ids}
        docs = await db.documents.find(flt).to_list(length=50)
        if not docs:
            raise ValueError("No completed documents available to summarize.")
        title = "Cross-Document Synthesis"
        source_docs = [{"id": d["id"], "name": d["original_filename"]} for d in docs]
        for d in docs[:10]:
            d_chunks = (
                await db.document_chunks.find({"user_id": user_id, "document_id": d["id"]})
                .sort("chunk_index", 1)
                .limit(4)
                .to_list(length=4)
            )
            chunks.extend(d_chunks)

    # Generate via Groq or honest extractive fallback
    provider = "local_extractive_fallback"
    content = ""
    if llm_client.configured and chunks:
        context = "\n\n".join(
            f"[{c.get('document_name', 'doc')} | p.{c.get('page_number', 1)}] {c.get('text', '')[:700]}"
            for c in chunks[:16]
        )
        prompt = (
            f"Write a clear, structured, well-grounded {summary_type.replace('_', ' ')} summary "
            f"titled '{title}'. Highlight key findings, core concepts, connections across passages, "
            "and practical takeaways. Rely strictly on the provided source passages; do not invent facts.\n\n"
            f"Sources:\n{context}"
        )
        out = await llm_client.chat_completion(
            messages=[
                {"role": "system", "content": "You are an accurate research summarization assistant."},
                {"role": "user", "content": prompt},
            ],
            operation=f"summary_{summary_type}",
            temperature=0.2,
            max_tokens=1000,
            user_id=user_id,
        )
        if out:
            content = out.strip()
            provider = f"groq/{llm_client.model}"

    if not content:
        content = _local_extractive_summary(chunks, title)

    now = datetime.now(timezone.utc).isoformat()
    existing_doc = await db.summaries.find_one(
        {
            "user_id": user_id,
            "summary_type": summary_type,
            "target_id": effective_target,
        }
    )
    summary_id = existing_doc["id"] if existing_doc else str(uuid.uuid4())
    record = {
        "id": summary_id,
        "user_id": user_id,
        "summary_type": summary_type,
        "target_id": effective_target,
        "title": title,
        "content": content,
        "provider": provider,
        "source_documents": source_docs,
        "chunk_count": len(chunks),
        "created_at": existing_doc["created_at"] if existing_doc else now,
        "updated_at": now,
    }
    await db.summaries.update_one(
        {"id": summary_id, "user_id": user_id},
        {"$set": record},
        upsert=True,
    )
    record["cached"] = False
    return record


async def compute_user_insights(db: Any, user_id: str) -> Dict[str, Any]:
    """Compute real cross-document insights, similarities, duplicates, centrality, and knowledge gaps."""
    docs = await db.documents.find({"user_id": user_id, "status": "Completed"}).to_list(length=500)
    entities = await db.entities.find({"user_id": user_id}).to_list(length=5000)
    rels = await db.relationships.find({"user_id": user_id}).to_list(length=10000)
    summaries = await db.summaries.find({"user_id": user_id}).sort("updated_at", -1).to_list(length=100)

    # 1. Frequently connected concepts (degree centrality)
    degree = Counter()
    for r in rels:
        degree[r["source_entity_id"]] += 1
        degree[r["target_entity_id"]] += 1

    top_concepts = sorted(
        [
            {
                "id": e["id"],
                "name": e["name"],
                "category": e.get("category", "Keyword"),
                "connections": degree.get(e["id"], 0),
                "document_count": len(e.get("source_document_ids") or []),
            }
            for e in entities
        ],
        key=lambda x: (x["connections"], x["document_count"]),
        reverse=True,
    )[:12]

    # 2. Topic / category distribution (emerging topics)
    cat_counts = Counter(e.get("category", "Keyword") for e in entities)
    emerging_topics = [
        {"topic": e["name"], "category": e.get("category"), "document_count": len(e.get("source_document_ids") or []), "connections": degree.get(e["id"], 0)}
        for e in entities
        if e.get("category") in ("Research Topic", "Technology", "Scientific Concept")
    ]
    emerging_topics.sort(key=lambda x: (x["document_count"], x["connections"]), reverse=True)

    # 3. Document similarity & duplicate detection via vector centroids + content hash
    centroids = vector_store.get_all_document_centroids(user_id)
    doc_map = {d["id"]: d for d in docs}
    similar_pairs: List[Dict[str, Any]] = []
    duplicate_pairs: List[Dict[str, Any]] = []
    doc_ids = list(centroids.keys())

    for i in range(len(doc_ids)):
        for j in range(i + 1, len(doc_ids)):
            a, b = doc_ids[i], doc_ids[j]
            da, db_doc = doc_map.get(a), doc_map.get(b)
            if not da or not db_doc:
                continue
            sim = float(np.dot(centroids[a], centroids[b]))
            sim = round(max(0.0, min(1.0, sim)), 4)
            hash_match = bool(da.get("content_hash") and da.get("content_hash") == db_doc.get("content_hash"))
            pair = {
                "doc_a_id": a,
                "doc_a_name": da["original_filename"],
                "doc_b_id": b,
                "doc_b_name": db_doc["original_filename"],
                "similarity": 1.0 if hash_match else sim,
                "reason": "exact_content_hash" if hash_match else "semantic_cosine_similarity",
            }
            if hash_match or sim >= 0.90:
                duplicate_pairs.append(pair)
            elif sim >= 0.35:
                similar_pairs.append(pair)

    similar_pairs.sort(key=lambda x: x["similarity"], reverse=True)
    duplicate_pairs.sort(key=lambda x: x["similarity"], reverse=True)

    # 4. Evidence-based knowledge gaps (entities mentioned in docs with 0-1 connections or single-source topics)
    knowledge_gaps = []
    for e in entities:
        deg = degree.get(e["id"], 0)
        dcount = len(e.get("source_document_ids") or [])
        if deg == 0:
            knowledge_gaps.append(
                {
                    "entity_id": e["id"],
                    "name": e["name"],
                    "category": e.get("category", "Keyword"),
                    "reason": "Isolated concept — no extracted relationships yet.",
                    "document_count": dcount,
                }
            )
        elif dcount == 1 and e.get("category") in ("Research Topic", "Scientific Concept"):
            knowledge_gaps.append(
                {
                    "entity_id": e["id"],
                    "name": e["name"],
                    "category": e.get("category", "Keyword"),
                    "reason": "Appears in only one document — consider adding corroborating sources.",
                    "document_count": dcount,
                }
            )

    clean_summaries = []
    for s in summaries:
        s.pop("_id", None)
        clean_summaries.append(s)

    return {
        "stats": {
            "completed_documents": len(docs),
            "total_entities": len(entities),
            "total_relationships": len(rels),
            "cross_document_concepts": sum(1 for e in entities if len(e.get("source_document_ids") or []) >= 2),
            "saved_summaries": len(clean_summaries),
        },
        "top_concepts": top_concepts,
        "emerging_topics": emerging_topics[:10],
        "category_distribution": [{"name": k, "count": v} for k, v in cat_counts.most_common()],
        "similar_documents": similar_pairs[:10],
        "duplicate_documents": duplicate_pairs[:10],
        "knowledge_gaps": knowledge_gaps[:12],
        "summaries": clean_summaries,
    }

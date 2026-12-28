from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.config import get_settings
from app.core.monitoring import (
    RAG_RETRIEVAL_DURATION,
    RAG_RETRIEVED_CHUNKS,
    RAG_RETRIEVAL_SIMILARITY,
    RAG_CITATION_COUNT,
    RAG_QUESTIONS_TOTAL,
    RAG_RESPONSE_DURATION,
)
from app.services.embeddings.vector_store import vector_store
from app.services.llm_client import llm_client


def _build_extractive_answer(question: str, citations: List[Dict[str, Any]]) -> str:
    """Honest, source-grounded extractive synthesis when GROQ_API_KEY is not configured."""
    q_tokens = {
        t for t in re.findall(r"[a-z0-9]{3,}", question.lower())
        if t not in {"the", "and", "for", "what", "which", "how", "why", "who", "are", "was", "from", "with", "that", "this", "about", "does", "can", "tell", "give", "show", "explain"}
    }
    scored_sents: List[tuple[float, str, int]] = []
    for idx, cit in enumerate(citations, start=1):
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", cit["passage"]) if len(s.strip()) >= 20]
        for s in sents:
            low = s.lower()
            overlap = sum(1 for tok in q_tokens if tok in low)
            score = cit["score"] * 2.0 + overlap * 0.6
            scored_sents.append((score, s, idx))

    scored_sents.sort(key=lambda x: x[0], reverse=True)
    selected = []
    seen = set()
    for _, s, ref_idx in scored_sents:
        key = s.lower()[:80]
        if key in seen:
            continue
        seen.add(key)
        selected.append(f"- {s} [{ref_idx}]")
        if len(selected) >= 4:
            break

    body = "\n".join(selected) if selected else f"- {citations[0]['passage'][:320]} [1]"
    return (
        "Based strictly on the passages retrieved from your uploaded documents:\n\n"
        f"{body}\n\n"
        "_Note: Generated in **local extractive mode** because `GROQ_API_KEY` is not configured. "
        "Add your Groq API key in `backend/.env` to enable full generative synthesis._"
    )


async def answer_rag_question(
    db: Any,
    user_id: str,
    question: str,
    conversation_id: Optional[str] = None,
    document_ids: Optional[List[str]] = None,
    top_k: int = 6,
) -> Dict[str, Any]:
    """Execute full RAG pipeline with strict citation grounding and persistence."""
    request_start = time.perf_counter()
    settings = get_settings()
    now = datetime.now(timezone.utc).isoformat()

    # Ensure conversation exists and belongs to user
    if conversation_id:
        conv = await db.conversations.find_one({"id": conversation_id, "user_id": user_id})
        if not conv:
            conversation_id = None

    if not conversation_id:
        conversation_id = str(uuid.uuid4())
        title = (question[:60] + "...") if len(question) > 60 else question
        await db.conversations.insert_one(
            {
                "id": conversation_id,
                "user_id": user_id,
                "title": title,
                "message_count": 0,
                "created_at": now,
                "updated_at": now,
            }
        )

    # Save user message
    user_msg = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "conversation_id": conversation_id,
        "role": "user",
        "content": question,
        "citations": [],
        "created_at": now,
    }
    await db.chat_messages.insert_one(user_msg)

    # Retrieve relevant chunks for this user
    user_docs = await db.documents.find({"user_id": user_id}).to_list(length=500)
    doc_map = {d["id"]: d for d in user_docs}

    v_status = vector_store.status()
    if v_status.get("using_fallback"):
        min_sim = 0.06
    else:
        min_sim = settings.RAG_MIN_SIMILARITY if not llm_client.configured else settings.RAG_MIN_SIMILARITY * 0.7
    retrieval_start = time.perf_counter()
    hits = await vector_store.search(
        user_id=user_id,
        query=question,
        top_k=top_k,
        document_ids=document_ids,
        min_score=min_sim,
    )

    RAG_RETRIEVAL_DURATION.observe(
        time.perf_counter() - retrieval_start
    )

    RAG_RETRIEVED_CHUNKS.observe(len(hits))

    for hit in hits:
        RAG_RETRIEVAL_SIMILARITY.observe(float(hit["score"]))

    # Build verified citations only from real persisted documents
    citations: List[Dict[str, Any]] = []
    for idx, h in enumerate(hits, start=1):
        doc = doc_map.get(h["document_id"])
        if not doc:
            continue
        citations.append(
            {
                "index": idx,
                "chunk_id": h["chunk_id"],
                "document_id": h["document_id"],
                "document_name": doc.get("original_filename") or h.get("document_name"),
                "file_type": doc.get("file_type", "txt"),
                "page_number": h.get("page_number", 1),
                "section": h.get("section", ""),
                "passage": h["text"][:600],
                "score": h["score"],
            }
        )

    RAG_CITATION_COUNT.observe(len(citations))

    provider = "insufficient_context"
    sufficient = len(citations) > 0

    if not sufficient:
        answer = (
            "I could not find sufficient supporting evidence in your uploaded documents to answer "
            "this question accurately.\n\n"
            "Try uploading relevant documents or rephrasing your question with terms that appear in "
            "your knowledge base."
        )
    else:
        # Load recent conversation history for follow-up context
        history = (
            await db.chat_messages.find({"user_id": user_id, "conversation_id": conversation_id})
            .sort("created_at", -1)
            .limit(8)
            .to_list(length=8)
        )
        history.reverse()

        groq_answer = None
        if llm_client.configured:
            context_blocks = [
                "[{}] Document: {} | {} (score={})\n{}".format(
                    c["index"],
                    c["document_name"],
                    c["section"] or ("Page " + str(c["page_number"])),
                    c["score"],
                    c["passage"],
                )
                for c in citations
            ]
            system_prompt = (
                "You are KNOVI-AI, a precise research assistant grounded strictly in the user's "
                "uploaded documents. Answer ONLY using the provided context passages. "
                "Cite sources inline using bracketed numbers like [1], [2] that match the provided passages. "
                "If the context does not contain enough information to answer completely, clearly state "
                "what is missing. Never fabricate citations, facts, or page numbers."
            )
            llm_messages = [{"role": "system", "content": system_prompt}]
            for m in history[:-1][-4:]:
                llm_messages.append({"role": m["role"], "content": m["content"][:1200]})
            llm_messages.append(
                {
                    "role": "user",
                    "content": (
                        "Retrieved context:\n\n"
                        + "\n\n---\n\n".join(context_blocks)
                        + f"\n\nQuestion: {question}"
                    ),
                }
            )
            groq_answer = await llm_client.chat_completion(
                messages=llm_messages,
                operation="rag_chat",
                temperature=0.2,
                max_tokens=1100,
                user_id=user_id,
            )

        if groq_answer:
            answer = groq_answer.strip()
            provider = f"groq/{llm_client.model}"
        else:
            answer = _build_extractive_answer(question, citations)
            provider = "local_extractive_fallback"

    resp_time = datetime.now(timezone.utc).isoformat()
    assistant_msg = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "conversation_id": conversation_id,
        "role": "assistant",
        "content": answer,
        "citations": citations,
        "provider": provider,
        "sufficient_context": sufficient,
        "created_at": resp_time,
    }
    await db.chat_messages.insert_one(assistant_msg)
    await db.conversations.update_one(
        {"id": conversation_id, "user_id": user_id},
        {"$set": {"updated_at": resp_time}, "$inc": {"message_count": 2}},
    )
    await db.activity_logs.insert_one(
        {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "action": "rag_question",
            "title": f"Asked: {question[:60]}",
            "metadata": {"conversation_id": conversation_id, "citations": len(citations), "provider": provider},
            "created_at": resp_time,
        }
    )

    RAG_QUESTIONS_TOTAL.labels(
        outcome="context_available" if sufficient else "insufficient_context"
    ).inc()

    RAG_RESPONSE_DURATION.observe(
        time.perf_counter() - request_start
    )

    assistant_msg.pop("_id", None)
    user_msg.pop("_id", None)
    return {
        "conversation_id": conversation_id,
        "user_message": user_msg,
        "assistant_message": assistant_msg,
    }

from __future__ import annotations

import json
import logging
import random
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status

from app.services.embeddings.vector_store import vector_store
from app.services.llm_client import llm_client

logger = logging.getLogger(__name__)


async def _load_scoped_context(
    db: Any,
    user_id: str,
    document_ids: List[str],
    topic: Optional[str],
    max_chunks: int = 24,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    """
    Validate user ownership of requested document_ids and return:
    (selected_docs, chunks, scoped_entities).
    """
    clean_ids = list(dict.fromkeys(d.strip() for d in (document_ids or []) if d and d.strip()))

    if clean_ids:
        docs = await db.documents.find(
            {"user_id": user_id, "id": {"$in": clean_ids}}
        ).to_list(length=200)
        found_ids = {d["id"] for d in docs}
        missing = [d for d in clean_ids if d not in found_ids]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more selected documents were not found or do not belong to your account.",
            )
    else:
        docs = await db.documents.find(
            {"user_id": user_id, "status": "Completed"}
        ).to_list(length=50)

    if not docs:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No completed documents available. Please upload and finish processing at least one document.",
        )

    doc_map = {d["id"]: d for d in docs}
    allowed_ids = list(doc_map.keys())

    chunks: List[Dict[str, Any]] = []
    if topic and topic.strip():
        hits = await vector_store.search(
            user_id=user_id,
            query=topic.strip(),
            top_k=max_chunks,
            document_ids=allowed_ids,
            min_score=0.02,
        )
        for h in hits:
            doc = doc_map.get(h["document_id"])
            if not doc:
                continue
            chunks.append(
                {
                    "id": h["chunk_id"],
                    "document_id": h["document_id"],
                    "document_name": doc.get("original_filename") or h.get("document_name"),
                    "page_number": h.get("page_number", 1),
                    "section": h.get("section", ""),
                    "text": h["text"],
                }
            )

    if not chunks:
        raw_chunks = await db.document_chunks.find(
            {"user_id": user_id, "document_id": {"$in": allowed_ids}}
        ).to_list(length=200)
        # Round-robin across documents for balanced multi-document coverage
        by_doc: Dict[str, List[Dict[str, Any]]] = {did: [] for did in allowed_ids}
        for c in raw_chunks:
            by_doc.setdefault(c["document_id"], []).append(c)
        for lst in by_doc.values():
            lst.sort(key=lambda x: x.get("chunk_index", 0))
        idx = 0
        while len(chunks) < max_chunks:
            added = False
            for did in allowed_ids:
                lst = by_doc.get(did, [])
                if idx < len(lst):
                    c = lst[idx]
                    doc = doc_map.get(did, {})
                    chunks.append(
                        {
                            "id": c["id"],
                            "document_id": did,
                            "document_name": doc.get("original_filename") or c.get("document_name", "Document"),
                            "page_number": c.get("page_number", 1),
                            "section": c.get("section", ""),
                            "text": c["text"],
                        }
                    )
                    added = True
                    if len(chunks) >= max_chunks:
                        break
            if not added:
                break
            idx += 1

    if not chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Selected documents do not contain processed text yet. Wait for processing to complete and try again.",
        )

    # Scoped entities/concepts for distractor generation & concept flashcards
    all_ents = await db.entities.find({"user_id": user_id}).to_list(length=1000)
    id_set = set(allowed_ids)
    scoped_ents = [
        e for e in all_ents if set(e.get("source_document_ids") or []) & id_set
    ]

    return docs, chunks, scoped_ents


def _extract_sentences_with_source(chunks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    seen = set()
    for c in chunks:
        sents = re.split(r"(?<=[.!?])\s+|\n+", c.get("text", ""))
        for s in sents:
            cleaned = re.sub(r"\s+", " ", s).strip()
            if len(cleaned) < 28 or len(cleaned) > 360:
                continue
            key = cleaned.lower()[:75]
            if key in seen:
                continue
            seen.add(key)
            items.append(
                {
                    "sentence": cleaned,
                    "document_id": c["document_id"],
                    "document_name": c["document_name"],
                    "page_number": c.get("page_number", 1),
                    "section": c.get("section", ""),
                    "chunk_id": c["id"],
                }
            )
    return items


def _build_local_flashcards(
    chunks: List[Dict[str, Any]],
    scoped_ents: List[Dict[str, Any]],
    count: int,
) -> List[Dict[str, Any]]:
    """Deterministic, strictly source-grounded flashcards from real document passages & concepts."""
    cards: List[Dict[str, Any]] = []
    seen_fronts = set()
    sent_items = _extract_sentences_with_source(chunks)

    # 1. Concept-anchored flashcards using real supporting sentences
    for ent in scoped_ents:
        if len(cards) >= count:
            break
        name = ent.get("name", "").strip()
        if len(name) < 2 or name.lower() in seen_fronts:
            continue
        match = next(
            (s for s in sent_items if re.search(rf"\b{re.escape(name.lower())}\b", s["sentence"].lower())),
            None,
        )
        if not match:
            continue
        seen_fronts.add(name.lower())
        front = f"What does the source explain about {name}?"
        cards.append(
            {
                "id": str(uuid.uuid4()),
                "front": front,
                "back": match["sentence"],
                "topic": name,
                "document_id": match["document_id"],
                "document_name": match["document_name"],
                "page_number": match["page_number"],
                "section": match["section"],
                "chunk_id": match["chunk_id"],
                "citation_snippet": match["sentence"],
            }
        )

    # 2. Fill remaining cards with direct key-fact sentence cards from chunks
    for idx, s in enumerate(sent_items):
        if len(cards) >= count:
            break
        key = s["sentence"].lower()[:50]
        if key in seen_fronts:
            continue
        seen_fronts.add(key)

        sent = s["sentence"]
        # Turn "X is/uses/depends on/enables Y" into a crisp Q/A card
        m = re.match(
            r"^([A-Z][^,.;:]{2,55}?)\s+(is|are|uses|use|relies on|depends on|provides|enables|monitors|connects to|powers)\s+(.+)$",
            sent,
        )
        if m:
            subj, verb, rest = m.group(1).strip(), m.group(2).strip(), m.group(3).strip().rstrip(".")
            front = f"According to {s['document_name']}, what {verb} {subj}?" if verb in ("is", "are") else f"What {verb} {subj} according to the document?"
            if verb in ("is", "are"):
                front = f"How does {s['document_name']} define or describe {subj}?"
            else:
                front = f"In {s['document_name']}, what does {subj} {verb.rstrip('s') if verb.endswith('s') and len(verb) > 3 else verb}?"
            back = f"{subj} {verb} {rest}."
        else:
            ref = s["section"] or f"Page {s['page_number']}"
            front = f"Key fact from {s['document_name']} ({ref}) — Fact #{idx + 1}"
            back = sent

        cards.append(
            {
                "id": str(uuid.uuid4()),
                "front": front,
                "back": back,
                "topic": s["section"] or s["document_name"],
                "document_id": s["document_id"],
                "document_name": s["document_name"],
                "page_number": s["page_number"],
                "section": s["section"],
                "chunk_id": s["chunk_id"],
                "citation_snippet": sent,
            }
        )

    return cards[:count]


def _build_local_quiz(
    chunks: List[Dict[str, Any]],
    scoped_ents: List[Dict[str, Any]],
    question_count: int,
) -> List[Dict[str, Any]]:
    """Deterministic, strictly source-grounded MCQ, true/false, and short-answer quiz."""
    sent_items = _extract_sentences_with_source(chunks)
    if not sent_items:
        return []

    term_pool = list(
        dict.fromkeys(
            e["name"].strip()
            for e in scoped_ents
            if 2 <= len(e.get("name", "").strip()) <= 45
        )
    )
    rng = random.Random(42)
    questions: List[Dict[str, Any]] = []
    sent_cursor = 0

    for i in range(question_count):
        if sent_cursor >= len(sent_items):
            if not sent_items:
                break
            sent_cursor = 0
        s = sent_items[sent_cursor]
        sent_cursor += 1
        q_type = ["mcq", "true_false", "short_answer"][i % 3]
        sentence = s["sentence"]

        citation = {
            "document_id": s["document_id"],
            "document_name": s["document_name"],
            "page_number": s["page_number"],
            "section": s["section"],
            "chunk_id": s["chunk_id"],
            "snippet": sentence,
        }

        if q_type == "mcq":
            # Find a real term present in this sentence to blank out
            target_term = next(
                (t for t in term_pool if re.search(rf"\b{re.escape(t)}\b", sentence, re.I)),
                None,
            )
            if target_term:
                blanked = re.sub(
                    rf"\b{re.escape(target_term)}\b",
                    "________",
                    sentence,
                    count=1,
                    flags=re.I,
                )
                distractors = [t for t in term_pool if t.lower() != target_term.lower()]
                rng.shuffle(distractors)
                options = [target_term] + distractors[:3]
                while len(options) < 4:
                    options.append(f"None of the other options ({len(options)})")
                rng.shuffle(options)
                questions.append(
                    {
                        "id": str(uuid.uuid4()),
                        "type": "mcq",
                        "question": f"Complete the statement from {s['document_name']}: \"{blanked}\"",
                        "options": options,
                        "correct_answer": target_term,
                        "explanation": f"The source states: \"{sentence}\"",
                        "citation": citation,
                    }
                )
                continue
            # Fallback to short_answer if no named concept matches this sentence
            q_type = "short_answer"

        if q_type == "true_false":
            make_false = (i % 2 == 1) and len(term_pool) >= 2
            statement = sentence
            answer = "True"
            if make_false:
                present = next(
                    (t for t in term_pool if re.search(rf"\b{re.escape(t)}\b", sentence, re.I)),
                    None,
                )
                swap = next((t for t in term_pool if present and t.lower() != present.lower()), None)
                if present and swap:
                    statement = re.sub(rf"\b{re.escape(present)}\b", swap, sentence, count=1, flags=re.I)
                    answer = "False"
            questions.append(
                {
                    "id": str(uuid.uuid4()),
                    "type": "true_false",
                    "question": f"True or False: {statement}",
                    "options": ["True", "False"],
                    "correct_answer": answer,
                    "explanation": (
                        f"This matches the source passage verbatim."
                        if answer == "True"
                        else f"False — the actual passage reads: \"{sentence}\""
                    ),
                    "citation": citation,
                }
            )
        else:
            # Short answer grounded in a real sentence
            target_term = next(
                (t for t in term_pool if re.search(rf"\b{re.escape(t)}\b", sentence, re.I)),
                None,
            )
            if target_term:
                blanked = re.sub(
                    rf"\b{re.escape(target_term)}\b",
                    "________",
                    sentence,
                    count=1,
                    flags=re.I,
                )
                prompt = f"Fill in the missing concept from {s['document_name']}: \"{blanked}\""
                correct = target_term
            else:
                words = [w for w in re.findall(r"[A-Za-z0-9\-]{4,}", sentence)]
                key_word = max(words, key=len) if words else "concept"
                blanked = sentence.replace(key_word, "________", 1)
                prompt = f"Identify the key term missing from this passage in {s['document_name']}: \"{blanked}\""
                correct = key_word
            questions.append(
                {
                    "id": str(uuid.uuid4()),
                    "type": "short_answer",
                    "question": prompt,
                    "options": [],
                    "correct_answer": correct,
                    "explanation": f"From the source: \"{sentence}\"",
                    "citation": citation,
                }
            )

    return questions[:question_count]


def _resolve_citation(item_idx: int, chunks: List[Dict[str, Any]], snippet: str) -> Dict[str, Any]:
    """Attach a guaranteed real chunk citation matching the snippet or indexed chunk."""
    clean_snip = (snippet or "").strip()
    if clean_snip:
        probe = clean_snip[:45].lower()
        for c in chunks:
            if probe and probe in c.get("text", "").lower():
                return {
                    "document_id": c["document_id"],
                    "document_name": c["document_name"],
                    "page_number": c.get("page_number", 1),
                    "section": c.get("section", ""),
                    "chunk_id": c["id"],
                    "snippet": clean_snip[:360],
                }
    c = chunks[item_idx % len(chunks)]
    return {
        "document_id": c["document_id"],
        "document_name": c["document_name"],
        "page_number": c.get("page_number", 1),
        "section": c.get("section", ""),
        "chunk_id": c["id"],
        "snippet": (clean_snip or c["text"][:280])[:360],
    }


async def generate_flashcards(
    db: Any,
    user_id: str,
    document_ids: List[str],
    topic: Optional[str] = None,
    count: int = 10,
) -> Dict[str, Any]:
    docs, chunks, scoped_ents = await _load_scoped_context(
        db, user_id, document_ids, topic, max_chunks=24
    )
    cards: List[Dict[str, Any]] = []
    mode = "extractive"

    if llm_client.configured:
        source_text = "\n\n".join(
            f"[SOURCE {i+1}] Doc: {c['document_name']} | Page {c['page_number']}\n{c['text'][:700]}"
            for i, c in enumerate(chunks[:12])
        )
        prompt = (
            f"Create exactly {count} study flashcards grounded STRICTLY in the source passages below"
            + (f" focusing on the topic '{topic}'." if topic else ".")
            + " Do NOT invent facts outside the provided text. Return valid JSON:\n"
            '{"flashcards":[{"front":"concise question or concept","back":"clear accurate answer","source_index":1,"snippet":"short exact supporting quote"}]}'
            f"\n\nPassages:\n{source_text}"
        )
        raw = await llm_client.chat_completion(
            messages=[
                {"role": "system", "content": "You create strictly source-grounded study flashcards in JSON."},
                {"role": "user", "content": prompt},
            ],
            operation="study_flashcards",
            temperature=0.2,
            max_tokens=1800,
            json_mode=True,
            user_id=user_id,
        )
        if raw:
            try:
                parsed = json.loads(raw)
                for idx, item in enumerate(parsed.get("flashcards", [])[:count]):
                    front = str(item.get("front", "")).strip()
                    back = str(item.get("back", "")).strip()
                    if not front or not back:
                        continue
                    src_i = max(0, int(item.get("source_index", 1)) - 1)
                    cit = _resolve_citation(src_i, chunks, str(item.get("snippet", "")))
                    cards.append(
                        {
                            "id": str(uuid.uuid4()),
                            "front": front,
                            "back": back,
                            "topic": topic or cit["section"] or cit["document_name"],
                            "document_id": cit["document_id"],
                            "document_name": cit["document_name"],
                            "page_number": cit["page_number"],
                            "section": cit["section"],
                            "chunk_id": cit["chunk_id"],
                            "citation_snippet": cit["snippet"],
                        }
                    )
                if cards:
                    mode = "ai"
            except Exception as exc:
                logger.warning("Failed to parse Groq flashcards JSON: %s", exc)

    if not cards:
        cards = _build_local_flashcards(chunks, scoped_ents, count)

    return {
        "flashcards": cards,
        "total": len(cards),
        "topic": topic,
        "document_ids": [d["id"] for d in docs],
        "documents": [{"id": d["id"], "name": d["original_filename"]} for d in docs],
        "generation_mode": mode,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


async def generate_quiz(
    db: Any,
    user_id: str,
    document_ids: List[str],
    topic: Optional[str] = None,
    question_count: int = 10,
) -> Dict[str, Any]:
    docs, chunks, scoped_ents = await _load_scoped_context(
        db, user_id, document_ids, topic, max_chunks=24
    )
    questions: List[Dict[str, Any]] = []
    mode = "extractive"

    if llm_client.configured:
        source_text = "\n\n".join(
            f"[SOURCE {i+1}] Doc: {c['document_name']} | Page {c['page_number']}\n{c['text'][:700]}"
            for i, c in enumerate(chunks[:12])
        )
        prompt = (
            f"Create exactly {question_count} quiz questions grounded STRICTLY in the passages below"
            + (f" focusing on '{topic}'." if topic else ".")
            + " Mix three types: 'mcq' (4 options), 'true_false' (options [\"True\",\"False\"]), and 'short_answer' (options []). "
            "Do NOT use outside knowledge. Return valid JSON:\n"
            '{"questions":[{"type":"mcq|true_false|short_answer","question":"...","options":["..."],"correct_answer":"...","explanation":"...","source_index":1,"snippet":"short exact quote"}]}'
            f"\n\nPassages:\n{source_text}"
        )
        raw = await llm_client.chat_completion(
            messages=[
                {"role": "system", "content": "You create strictly source-grounded quizzes in JSON."},
                {"role": "user", "content": prompt},
            ],
            operation="study_quiz",
            temperature=0.25,
            max_tokens=2400,
            json_mode=True,
            user_id=user_id,
        )
        if raw:
            try:
                parsed = json.loads(raw)
                for idx, item in enumerate(parsed.get("questions", [])[:question_count]):
                    q_text = str(item.get("question", "")).strip()
                    correct = str(item.get("correct_answer", "")).strip()
                    if not q_text or not correct:
                        continue
                    q_type = str(item.get("type", "mcq")).lower()
                    if q_type not in ("mcq", "true_false", "short_answer"):
                        q_type = "mcq"
                    opts = item.get("options") or []
                    if q_type == "true_false":
                        opts = ["True", "False"]
                    elif q_type == "short_answer":
                        opts = []
                    src_i = max(0, int(item.get("source_index", 1)) - 1)
                    cit = _resolve_citation(src_i, chunks, str(item.get("snippet", "")))
                    questions.append(
                        {
                            "id": str(uuid.uuid4()),
                            "type": q_type,
                            "question": q_text,
                            "options": [str(o) for o in opts],
                            "correct_answer": correct,
                            "explanation": str(item.get("explanation", "")).strip() or f"Supported by {cit['document_name']}.",
                            "citation": cit,
                        }
                    )
                if questions:
                    mode = "ai"
            except Exception as exc:
                logger.warning("Failed to parse Groq quiz JSON: %s", exc)

    if not questions:
        questions = _build_local_quiz(chunks, scoped_ents, question_count)

    return {
        "questions": questions,
        "total": len(questions),
        "topic": topic,
        "document_ids": [d["id"] for d in docs],
        "documents": [{"id": d["id"], "name": d["original_filename"]} for d in docs],
        "generation_mode": mode,
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }

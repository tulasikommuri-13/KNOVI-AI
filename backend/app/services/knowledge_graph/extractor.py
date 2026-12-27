
from __future__ import annotations

import asyncio
import json
import logging
import re
import uuid
from collections import Counter
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from app.services.llm_client import llm_client

logger = logging.getLogger(__name__)

# Domain lexicon for grounded local fallback NLP extraction
TECH_TERMS = {
    "machine learning", "deep learning", "neural network", "neural networks",
    "artificial intelligence", "natural language processing", "computer vision",
    "reinforcement learning", "transformer", "transformers", "large language model",
    "llm", "rag", "retrieval augmented generation", "knowledge graph", "knowledge graphs",
    "vector database", "faiss", "embeddings", "sentence transformers", "bert", "gpt",
    "groq", "langchain", "fastapi", "react", "python", "javascript", "typescript",
    "mongodb", "mongodb atlas", "redis", "celery", "prometheus", "grafana", "langfuse",
    "docker", "kubernetes", "cloud computing", "cybersecurity", "blockchain",
    "edge computing", "internet of things", "iot", "data science", "big data",
    "api", "rest api", "jwt", "oauth", "encryption", "bcrypt", "ocr", "pymupdf",
    "scikit-learn", "tensorflow", "pytorch", "sql", "nosql", "graphql", "vite",
    "tailwind css", "node.js", "uvicorn", "pydantic", "pytest", "locust",
    "semantic search", "cosine similarity", "clustering", "classification", "regression",
    "supervised learning", "unsupervised learning", "transfer learning", "fine-tuning",
}

ORG_SUFFIXES = (
    "Inc", "Inc.", "Corp", "Corp.", "Ltd", "Ltd.", "LLC", "University", "Institute",
    "Laboratory", "Labs", "Lab", "Foundation", "Organization", "Association",
    "College", "Department", "Group", "Systems", "Technologies",
)

STOP_ENTITIES = {
    "the", "this", "that", "these", "those", "however", "therefore", "furthermore",
    "moreover", "addition", "example", "summary", "conclusion", "introduction",
    "chapter", "section", "page", "slide", "figure", "table", "abstract", "overview",
    "results", "methods", "methodology", "discussion", "references", "appendix",
    "note", "notes", "important", "key", "first", "second", "third", "finally",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
}

REL_PATTERNS: List[Tuple[re.Pattern, str]] = [
    (re.compile(r"\b(?:uses|using|utilizes|utilized|powered by|leverages|built with|employs)\b", re.I), "uses"),
    (re.compile(r"\b(?:depends on|relies on|requires|based on|built on)\b", re.I), "depends_on"),
    (re.compile(r"\b(?:part of|component of|module of|subset of|belongs to|within)\b", re.I), "part_of"),
    (re.compile(r"\b(?:developed by|created by|built by|designed by|authored by|made by)\b", re.I), "developed_by"),
    (re.compile(r"\b(?:works for|employed by|at)\b", re.I), "works_for"),
    (re.compile(r"\b(?:collaborates with|partners with|works with|together with)\b", re.I), "collaborates_with"),
    (re.compile(r"\b(?:causes|leads to|results in|triggers|produces|enables)\b", re.I), "causes"),
    (re.compile(r"\b(?:influences|impacts|affects|improves|enhances|shapes)\b", re.I), "influences"),
    (re.compile(r"\b(?:studies|analyzes|investigates|explores|researches|examines)\b", re.I), "studies"),
]


def normalize_entity_name(name: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+\-# ]+", " ", name.lower())).strip()


def _infer_category_local(name: str, context: str) -> str:
    low = name.lower()
    if low in TECH_TERMS or re.fullmatch(r"[A-Z]{2,6}", name):
        if any(w in low for w in ("learning", "network", "intelligence", "processing", "vision", "search", "science", "security", "computing", "similarity", "graph")):
            return "Research Topic"
        return "Technology"
    if any(name.endswith(sfx) for sfx in ORG_SUFFIXES):
        if any(w in low for w in ("inc", "corp", "ltd", "llc", "technologies", "systems")):
            return "Company"
        return "Organization"
    ctx_low = context.lower()
    if re.search(rf"\b(dr\.?|prof\.?|author|researcher|engineer|scientist)\s+{re.escape(low)}", ctx_low):
        return "Person"
    if any(w in low for w in ("algorithm", "theorem", "model", "architecture", "protocol", "method", "mechanism", "entropy", "gradient")):
        return "Scientific Concept"
    if any(w in low for w in ("project", "platform", "framework", "system", "engine", "assistant")):
        return "Project"
    if any(w in low for w in ("conference", "summit", "workshop", "hackathon", "symposium")):
        return "Event"
    return "Keyword"


def _local_extract_from_chunk(chunk: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Deterministic, strictly source-grounded local NLP extraction."""
    text = chunk.get("text", "")
    entities: Dict[str, Dict[str, Any]] = {}

    def add_ent(name: str, category: str, confidence: float, snippet: str) -> None:
        cleaned = re.sub(r"\s+", " ", name).strip(" ,.;:()[]{}\"'")
        if len(cleaned) < 2 or len(cleaned) > 60:
            return
        norm = normalize_entity_name(cleaned)
        if not norm or norm in STOP_ENTITIES or norm.isdigit():
            return
        if norm not in entities:
            entities[norm] = {
                "name": cleaned,
                "normalized_name": norm,
                "category": category,
                "description": f"Extracted from {chunk.get('document_name', 'document')} ({chunk.get('section', 'section')}).",
                "confidence": round(confidence, 2),
                "passage": snippet[:360],
                "chunk_id": chunk["id"],
                "page_number": chunk.get("page_number", 1),
                "section": chunk.get("section", ""),
            }

    # Split into sentences for accurate supporting passages and relations
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if len(s.strip()) >= 12]

    # 1. Domain technology & research term matches
    low_text = text.lower()
    for term in sorted(TECH_TERMS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(term)}\b", low_text):
            # Find matching sentence for supporting passage
            snippet = next((s for s in sentences if term in s.lower()), text[:280])
            display = term.upper() if len(term) <= 4 and term in {"llm", "rag", "iot", "api", "jwt", "ocr", "sql"} else term.title()
            cat = _infer_category_local(display, snippet)
            add_ent(display, cat, 0.86, snippet)

    # 2. Proper nouns / capitalized multi-word phrases / acronyms
    proper_re = re.compile(r"\b([A-Z][a-zA-Z0-9\-]+(?:\s+[A-Z][a-zA-Z0-9\-]+){0,3})\b")
    acronym_re = re.compile(r"\b([A-Z]{2,6})\b")
    common_acronyms_skip = {"THE", "AND", "FOR", "NOT", "BUT", "ALL", "ARE", "WAS", "PDF", "TXT", "DOC", "PAGE", "TODO", "NOTE"}

    for sent in sentences:
        for m in proper_re.finditer(sent):
            cand = m.group(1).strip()
            words = cand.split()
            if len(words) == 1 and m.start() == 0:
                continue  # Ignore lone sentence-initial capitalized word
            if normalize_entity_name(cand) in STOP_ENTITIES:
                continue
            if len(words) == 1 and len(cand) < 4:
                continue
            cat = _infer_category_local(cand, sent)
            conf = 0.78 if len(words) >= 2 else 0.65
            add_ent(cand, cat, conf, sent)

        for m in acronym_re.finditer(sent):
            acr = m.group(1)
            if acr not in common_acronyms_skip:
                add_ent(acr, "Technology", 0.72, sent)

    # Limit per chunk to keep graph clean and high-signal
    ent_list = sorted(entities.values(), key=lambda e: e["confidence"], reverse=True)[:12]
    ent_norms = {e["normalized_name"]: e for e in ent_list}

    # 3. Sentence-level relationship extraction
    relations: List[Dict[str, Any]] = []
    seen_pairs = set()
    for sent in sentences:
        sent_low = sent.lower()
        present = [
            e for e in ent_list if re.search(rf"\b{re.escape(e['name'].lower())}\b", sent_low)
        ]
        if len(present) < 2:
            continue
        rel_type = "related_to"
        confidence = 0.58
        for pat, rtype in REL_PATTERNS:
            if pat.search(sent):
                rel_type = rtype
                confidence = 0.76
                break
        for i in range(len(present)):
            for j in range(i + 1, min(len(present), i + 4)):
                src = present[i]
                tgt = present[j]
                if src["normalized_name"] == tgt["normalized_name"]:
                    continue
                key = (src["normalized_name"], tgt["normalized_name"], rel_type)
                rev_key = (tgt["normalized_name"], src["normalized_name"], rel_type)
                if key in seen_pairs or rev_key in seen_pairs:
                    continue
                seen_pairs.add(key)
                relations.append(
                    {
                        "source_name": src["name"],
                        "target_name": tgt["name"],
                        "relationship_type": rel_type,
                        "description": f"{src['name']} {rel_type.replace('_', ' ')} {tgt['name']}",
                        "passage": sent[:360],
                        "chunk_id": chunk["id"],
                        "page_number": chunk.get("page_number", 1),
                        "section": chunk.get("section", ""),
                        "confidence": confidence,
                    }
                )
    return ent_list, relations[:14]


async def _groq_extract_from_chunk(
    chunk: Dict[str, Any], user_id: str
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool]:
    """Extract entities and relationships via Groq JSON mode. Returns (entities, rels, used_groq)."""
    if not llm_client.configured:
        return [], [], False

    system_prompt = (
        "You are an exact information-extraction engine for a knowledge graph. "
        "Extract ONLY entities and relationships explicitly supported by the provided passage. "
        "Do NOT invent or infer unsupported facts. Return strictly valid JSON with keys "
        "'entities' and 'relationships'.\n"
        "Allowed entity categories: Person, Organization, Company, Technology, "
        "Research Topic, Scientific Concept, Project, Location, Event, Product, Keyword.\n"
        "Allowed relationship types: works_for, developed_by, related_to, depends_on, "
        "part_of, uses, collaborates_with, causes, influences, studies, belongs_to.\n"
        "Schema:\n"
        '{"entities":[{"name":"...","category":"...","description":"...","confidence":0.0-1.0,"passage":"exact quote from text"}],'
        '"relationships":[{"source":"...","target":"...","type":"...","description":"...","confidence":0.0-1.0,"passage":"exact quote"}]}'
    )
    user_prompt = (
        f"Document: {chunk.get('document_name', 'document')} | Page {chunk.get('page_number', 1)}\n"
        f"Passage:\n{chunk.get('text', '')[:2500]}"
    )

    raw = await llm_client.chat_completion(
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        operation="entity_extraction",
        temperature=0.0,
        max_tokens=1200,
        json_mode=True,
        user_id=user_id,
    )
    if not raw:
        return [], [], False

    try:
        parsed = json.loads(raw)
        chunk_text = chunk.get("text", "")
        ents: List[Dict[str, Any]] = []
        for item in parsed.get("entities", [])[:14]:
            name = str(item.get("name", "")).strip()
            if not name or len(name) < 2:
                continue
            passage = str(item.get("passage", "")).strip() or chunk_text[:280]
            ents.append(
                {
                    "name": name[:120],
                    "normalized_name": normalize_entity_name(name),
                    "category": str(item.get("category", "Keyword"))[:50],
                    "description": str(item.get("description", ""))[:500],
                    "confidence": max(0.1, min(1.0, float(item.get("confidence", 0.85)))),
                    "passage": passage[:400],
                    "chunk_id": chunk["id"],
                    "page_number": chunk.get("page_number", 1),
                    "section": chunk.get("section", ""),
                }
            )

        rels: List[Dict[str, Any]] = []
        for item in parsed.get("relationships", [])[:16]:
            src = str(item.get("source", "")).strip()
            tgt = str(item.get("target", "")).strip()
            if not src or not tgt or normalize_entity_name(src) == normalize_entity_name(tgt):
                continue
            rels.append(
                {
                    "source_name": src[:120],
                    "target_name": tgt[:120],
                    "relationship_type": str(item.get("type", "related_to")).lower().replace(" ", "_")[:40],
                    "description": str(item.get("description", f"{src} -> {tgt}"))[:400],
                    "passage": str(item.get("passage", "")).strip()[:400] or chunk_text[:280],
                    "chunk_id": chunk["id"],
                    "page_number": chunk.get("page_number", 1),
                    "section": chunk.get("section", ""),
                    "confidence": max(0.1, min(1.0, float(item.get("confidence", 0.8)))),
                }
            )
        return ents, rels, True
    except Exception as exc:
        logger.warning("Failed to parse Groq extraction JSON: %s", exc)
        return [], [], False


async def extract_and_persist_graph_data(
    db: Any,
    user_id: str,
    document_id: str,
    document_name: str,
    chunks: List[Dict[str, Any]],
) -> Tuple[int, int, str]:
    """
    Extract entities and relationships from chunks, deduplicate across user's documents,
    and persist with full chunk/page/passage traceability.
    Returns (entity_count, relationship_count, extraction_provider).
    """
    now = datetime.now(timezone.utc).isoformat()
    provider = "local_nlp_fallback"

    # Cap Groq calls per document to protect free-tier rate limits.
    groq_chunk_limit = 8
    groq_concurrency = 3

    all_raw_ents: List[Dict[str, Any]] = []
    all_raw_rels: List[Dict[str, Any]] = []

    async def extract_with_limit(
        chunk: Dict[str, Any],
        semaphore: asyncio.Semaphore,
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], bool]:
        async with semaphore:
            return await _groq_extract_from_chunk(chunk, user_id)

    groq_chunks = chunks[:groq_chunk_limit] if llm_client.configured else []
    semaphore = asyncio.Semaphore(groq_concurrency)

    groq_results = await asyncio.gather(
        *[
            extract_with_limit(chunk, semaphore)
            for chunk in groq_chunks
        ],
        return_exceptions=True,
    )

    for idx, chunk in enumerate(chunks):
        if idx < len(groq_results):
            result = groq_results[idx]
            if isinstance(result, Exception):
                logger.warning("Groq extraction failed for chunk %s: %s", idx, result)
                ents, rels = _local_extract_from_chunk(chunk)
            else:
                ents, rels, used_groq = result
                if used_groq:
                    provider = f"groq/{llm_client.model}"
                else:
                    ents, rels = _local_extract_from_chunk(chunk)
        else:
            ents, rels = _local_extract_from_chunk(chunk)

        all_raw_ents.extend(ents)
        all_raw_rels.extend(rels)

    # Deduplicate entities across chunks AND existing user entities
    entity_map: Dict[str, Dict[str, Any]] = {}
    existing_docs = await db.entities.find({"user_id": user_id}).to_list(length=5000)
    for ex in existing_docs:
        entity_map[ex["normalized_name"]] = ex

    touched_entity_ids = set()
    for raw_e in all_raw_ents:
        norm = raw_e["normalized_name"]
        if not norm:
            continue
        source_ref = {
            "document_id": document_id,
            "document_name": document_name,
            "chunk_id": raw_e["chunk_id"],
            "page_number": raw_e["page_number"],
            "section": raw_e.get("section", ""),
            "passage": raw_e["passage"],
        }
        if norm in entity_map:
            ent = entity_map[norm]
            if document_id not in ent.get("source_document_ids", []):
                ent.setdefault("source_document_ids", []).append(document_id)
            if raw_e["chunk_id"] not in ent.get("source_chunk_ids", []):
                ent.setdefault("source_chunk_ids", []).append(raw_e["chunk_id"])
            passages = ent.setdefault("supporting_passages", [])
            if not any(p.get("chunk_id") == raw_e["chunk_id"] for p in passages) and len(passages) < 12:
                passages.append(source_ref)
            ent["confidence"] = round(max(float(ent.get("confidence", 0.5)), raw_e["confidence"]), 2)
            ent["updated_at"] = now
            await db.entities.update_one(
                {"id": ent["id"], "user_id": user_id},
                {
                    "$set": {
                        "source_document_ids": ent["source_document_ids"],
                        "source_chunk_ids": ent["source_chunk_ids"],
                        "supporting_passages": ent["supporting_passages"],
                        "confidence": ent["confidence"],
                        "updated_at": now,
                    }
                },
            )
            touched_entity_ids.add(ent["id"])
        else:
            ent_id = str(uuid.uuid4())
            ent = {
                "id": ent_id,
                "user_id": user_id,
                "name": raw_e["name"],
                "normalized_name": norm,
                "category": raw_e["category"],
                "description": raw_e["description"],
                "tags": [raw_e["category"].lower().replace(" ", "-")],
                "confidence": round(raw_e["confidence"], 2),
                "origin": "ai_extracted",
                "extraction_provider": provider,
                "source_document_ids": [document_id],
                "source_chunk_ids": [raw_e["chunk_id"]],
                "supporting_passages": [source_ref],
                "created_at": now,
                "updated_at": now,
            }
            await db.entities.insert_one(ent)
            entity_map[norm] = ent
            touched_entity_ids.add(ent_id)

    # Deduplicate and persist relationships
    existing_rels = await db.relationships.find({"user_id": user_id}).to_list(length=10000)
    rel_keys = {
        (r["source_entity_id"], r["target_entity_id"], r["relationship_type"]): r
        for r in existing_rels
    }

    doc_rel_count = 0
    for raw_r in all_raw_rels:
        sn = normalize_entity_name(raw_r["source_name"])
        tn = normalize_entity_name(raw_r["target_name"])
        src_ent = entity_map.get(sn)
        tgt_ent = entity_map.get(tn)
        if not src_ent or not tgt_ent or src_ent["id"] == tgt_ent["id"]:
            continue
        key = (src_ent["id"], tgt_ent["id"], raw_r["relationship_type"])
        if key in rel_keys:
            doc_rel_count += 1
            continue
        rel_doc = {
            "id": str(uuid.uuid4()),
            "user_id": user_id,
            "source_entity_id": src_ent["id"],
            "source_entity_name": src_ent["name"],
            "target_entity_id": tgt_ent["id"],
            "target_entity_name": tgt_ent["name"],
            "relationship_type": raw_r["relationship_type"],
            "description": raw_r["description"],
            "confidence": round(raw_r["confidence"], 2),
            "origin": "ai_extracted",
            "source_document_id": document_id,
            "source_document_name": document_name,
            "source_chunk_id": raw_r["chunk_id"],
            "page_number": raw_r["page_number"],
            "section": raw_r.get("section", ""),
            "supporting_passage": raw_r["passage"],
            "created_at": now,
            "updated_at": now,
        }
        await db.relationships.insert_one(rel_doc)
        rel_keys[key] = rel_doc
        doc_rel_count += 1

    # Also store/update user's primary knowledge_graph metadata record
    await db.knowledge_graphs.update_one(
        {"user_id": user_id, "is_default": True},
        {
            "$set": {
                "user_id": user_id,
                "name": "Personal Knowledge Graph",
                "is_default": True,
                "updated_at": now,
            },
            "$inc": {},
        },
        upsert=True,
    )

    return len(touched_entity_ids), doc_rel_count, provider

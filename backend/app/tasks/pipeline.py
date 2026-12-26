from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.monitoring import DOCUMENT_PROCESSED_TOTAL
from app.database.connection import get_db
from app.services.document_processing.extractor import chunk_sections, extract_document
from app.services.embeddings.vector_store import vector_store
from app.services.knowledge_graph.extractor import extract_and_persist_graph_data
from app.services.knowledge_graph.graph_service import cleanup_document_graph_refs

logger = logging.getLogger(__name__)


async def _set_status(
    db: Any,
    user_id: str,
    document_id: str,
    status: str,
    progress: int,
    stage: str,
    extra: dict | None = None,
) -> None:
    update = {
        "status": status,
        "progress": progress,
        "current_stage": stage,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    if extra:
        update.update(extra)
    await db.documents.update_one(
        {"id": document_id, "user_id": user_id},
        {"$set": update},
    )


async def process_document_pipeline(document_id: str, user_id: str, is_reprocess: bool = False) -> None:
    """
    Idempotent end-to-end document processing pipeline:
    Extracting -> Chunking -> Embedding -> Entity extraction ->
    Relationship extraction -> Graph generation -> Completed.
    """
    db = await get_db()
    doc = await db.documents.find_one({"id": document_id, "user_id": user_id})
    if not doc:
        logger.warning("Document %s not found for user %s", document_id, user_id)
        return

    file_path = Path(doc["storage_path"])
    if not file_path.exists():
        await _set_status(
            db, user_id, document_id, "Failed", 0, "Failed",
            {"error_message": "Uploaded file is missing on server storage."},
        )
        DOCUMENT_PROCESSED_TOTAL.labels(status="failed").inc()
        return

    try:
        # Clean previous artifacts if reprocessing
        if is_reprocess:
            await db.document_chunks.delete_many({"user_id": user_id, "document_id": document_id})
            await vector_store.delete_document(user_id, document_id)
            await cleanup_document_graph_refs(db, user_id, document_id)

        # 1. Extracting
        await _set_status(db, user_id, document_id, "Extracting", 15, "Extracting text & metadata", {"error_message": None})
        extraction = await asyncio.to_thread(extract_document, file_path, doc["file_type"])
        if not extraction.full_text.strip():
            raise ValueError(
                "No readable text could be extracted from this file. "
                "If this is a scanned PDF, install Tesseract OCR and set TESSERACT_CMD."
            )

        # 2. Chunking
        await _set_status(
            db, user_id, document_id, "Chunking", 35, "Splitting into source-traceable chunks",
            {"page_count": extraction.page_count, "word_count": extraction.word_count, "ocr_used": extraction.ocr_used},
        )
        chunks = chunk_sections(
            sections=extraction.sections,
            document_id=document_id,
            user_id=user_id,
            document_name=doc["original_filename"],
        )
        if not chunks:
            raise ValueError("Document produced zero indexable chunks.")

        await db.document_chunks.delete_many({"user_id": user_id, "document_id": document_id})
        await db.document_chunks.insert_many(chunks)

        # 3. Embedding & Vector Indexing
        await _set_status(
            db, user_id, document_id, "Embedding", 55, "Generating vector embeddings & indexing",
            {"chunk_count": len(chunks)},
        )
        await vector_store.upsert_document_chunks(user_id, document_id, chunks)

        # 4. Entity & Relationship Extraction + Graph Generation
        await _set_status(db, user_id, document_id, "Entity extraction", 72, "Extracting entities & key concepts")
        await _set_status(db, user_id, document_id, "Relationship extraction", 82, "Identifying entity relationships")
        entity_count, rel_count, provider = await extract_and_persist_graph_data(
            db=db,
            user_id=user_id,
            document_id=document_id,
            document_name=doc["original_filename"],
            chunks=chunks,
        )

        # 5. Graph Generation Complete
        await _set_status(db, user_id, document_id, "Graph generation", 94, "Updating interconnected knowledge graph")

        await _set_status(
            db,
            user_id,
            document_id,
            "Completed",
            100,
            "Completed",
            {
                "page_count": extraction.page_count,
                "word_count": extraction.word_count,
                "chunk_count": len(chunks),
                "entity_count": entity_count,
                "relationship_count": rel_count,
                "ocr_used": extraction.ocr_used,
                "extraction_provider": provider,
                "embedding_provider": vector_store.status()["provider"],
                "error_message": None,
                "processed_at": datetime.now(timezone.utc).isoformat(),
            },
        )
        await db.activity_logs.insert_one(
            {
                "id": str(uuid.uuid4()),
                "user_id": user_id,
                "action": "document_processed",
                "title": f"Processed {doc['original_filename']}",
                "metadata": {
                    "document_id": document_id,
                    "chunks": len(chunks),
                    "entities": entity_count,
                    "relationships": rel_count,
                    "provider": provider,
                },
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        DOCUMENT_PROCESSED_TOTAL.labels(status="completed").inc()
        logger.info(
            "Processed doc %s (%s): %d chunks, %d entities, %d rels [%s]",
            document_id,
            doc["original_filename"],
            len(chunks),
            entity_count,
            rel_count,
            provider,
        )
    except Exception as exc:
        logger.exception("Document pipeline failed for %s: %s", document_id, exc)
        await _set_status(
            db,
            user_id,
            document_id,
            "Failed",
            0,
            "Failed",
            {"error_message": str(exc)[:500]},
        )
        DOCUMENT_PROCESSED_TOTAL.labels(status="failed").inc()

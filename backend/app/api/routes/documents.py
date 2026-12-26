from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from app.core.config import get_settings
from app.core.security import ALLOWED_EXTENSIONS, get_current_user, sanitize_filename
from app.database.connection import get_db
from app.services.embeddings.vector_store import vector_store
from app.services.knowledge_graph.graph_service import cleanup_document_graph_refs
from app.tasks.celery_app import dispatcher

router = APIRouter(prefix="/documents", tags=["Documents"])


def _clean_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(doc)
    out.pop("_id", None)
    out.pop("storage_path", None)
    return out


@router.post("/upload", status_code=status.HTTP_202_ACCEPTED)
async def upload_documents(
    files: List[UploadFile] = File(...),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    settings = get_settings()
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    db = await get_db()
    user_id = current_user["id"]
    user_dir = settings.uploads_path / user_id
    user_dir.mkdir(parents=True, exist_ok=True)

    uploaded: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []

    for upload in files:
        raw_name = upload.filename or "document.txt"
        safe_name = sanitize_filename(raw_name)
        ext = Path(safe_name).suffix.lower()

        if ext not in ALLOWED_EXTENSIONS:
            errors.append(
                {
                    "filename": raw_name,
                    "error": f"Unsupported file type '{ext}'. Allowed: PDF, DOCX, PPTX, TXT, MD.",
                }
            )
            continue

        content = await upload.read()
        if not content:
            errors.append({"filename": raw_name, "error": "File is empty."})
            continue
        if len(content) > settings.max_upload_bytes:
            errors.append(
                {
                    "filename": raw_name,
                    "error": f"File exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB limit.",
                }
            )
            continue

        doc_id = str(uuid.uuid4())
        stored_name = f"{doc_id}_{safe_name}"
        dest = user_dir / stored_name

        # Double-check path stays inside user upload dir
        if not str(dest.resolve()).startswith(str(user_dir.resolve())):
            errors.append({"filename": raw_name, "error": "Invalid file path."})
            continue

        async with aiofiles.open(dest, "wb") as f:
            await f.write(content)

        content_hash = hashlib.sha256(content).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        doc_record = {
            "id": doc_id,
            "user_id": user_id,
            "filename": stored_name,
            "original_filename": safe_name,
            "storage_path": str(dest),
            "file_type": ext.lstrip("."),
            "file_size": len(content),
            "content_hash": content_hash,
            "page_count": 0,
            "word_count": 0,
            "chunk_count": 0,
            "entity_count": 0,
            "relationship_count": 0,
            "status": "Queued",
            "progress": 5,
            "current_stage": "Queued for processing",
            "ocr_used": False,
            "error_message": None,
            "tags": [],
            "created_at": now,
            "updated_at": now,
        }
        await db.documents.insert_one(doc_record)
        mode = await dispatcher.enqueue(doc_id, user_id, is_reprocess=False)

        item = _clean_doc(doc_record)
        item["queue_mode"] = mode
        uploaded.append(item)

    if not uploaded and errors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"message": "No valid files could be uploaded.", "errors": errors},
        )

    return {"uploaded": uploaded, "errors": errors}


@router.get("")
async def list_documents(
    status_filter: str | None = Query(default=None, alias="status"),
    file_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    flt: Dict[str, Any] = {"user_id": current_user["id"]}
    if status_filter:
        flt["status"] = status_filter
    if file_type:
        flt["file_type"] = file_type.lower().lstrip(".")

    docs = await db.documents.find(flt).sort("created_at", -1).to_list(length=500)
    if search:
        q = search.lower()
        docs = [d for d in docs if q in d.get("original_filename", "").lower()]
    return {"documents": [_clean_doc(d) for d in docs], "total": len(docs)}


@router.get("/{document_id}")
async def get_document_details(
    document_id: str,
    include_chunks: bool = Query(default=True),
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    doc = await db.documents.find_one({"id": document_id, "user_id": user_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    result: Dict[str, Any] = {"document": _clean_doc(doc)}
    if include_chunks:
        chunks = (
            await db.document_chunks.find({"user_id": user_id, "document_id": document_id})
            .sort("chunk_index", 1)
            .to_list(length=500)
        )
        for c in chunks:
            c.pop("_id", None)
        result["chunks"] = chunks

    # Associated entities for this document
    entities = await db.entities.find({"user_id": user_id}).to_list(length=2000)
    doc_entities = [
        {
            "id": e["id"],
            "name": e["name"],
            "category": e.get("category", "Keyword"),
            "confidence": e.get("confidence", 0.7),
            "origin": e.get("origin", "ai_extracted"),
        }
        for e in entities
        if document_id in (e.get("source_document_ids") or [])
    ]
    result["entities"] = doc_entities[:100]

    # Saved summary if present (never regenerated automatically!)
    summary = await db.summaries.find_one(
        {"user_id": user_id, "summary_type": "document", "target_id": document_id}
    )
    if summary:
        summary.pop("_id", None)
    result["summary"] = summary
    return result


@router.get("/{document_id}/status")
async def get_document_status(
    document_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    doc = await db.documents.find_one({"id": document_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {
        "id": doc["id"],
        "status": doc["status"],
        "progress": doc.get("progress", 0),
        "current_stage": doc.get("current_stage", doc["status"]),
        "error_message": doc.get("error_message"),
        "updated_at": doc["updated_at"],
        "chunk_count": doc.get("chunk_count", 0),
        "entity_count": doc.get("entity_count", 0),
        "relationship_count": doc.get("relationship_count", 0),
    }


@router.get("/{document_id}/file")
async def download_document_file(
    document_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    doc = await db.documents.find_one({"id": document_id, "user_id": current_user["id"]})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = Path(doc.get("storage_path", ""))
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found.")
    return FileResponse(path=str(path), filename=doc["original_filename"])


@router.post("/{document_id}/reprocess", status_code=status.HTTP_202_ACCEPTED)
async def reprocess_document(
    document_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    doc = await db.documents.find_one({"id": document_id, "user_id": user_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    await db.documents.update_one(
        {"id": document_id, "user_id": user_id},
        {
            "$set": {
                "status": "Queued",
                "progress": 5,
                "current_stage": "Queued for reprocessing",
                "error_message": None,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }
        },
    )
    mode = await dispatcher.enqueue(document_id, user_id, is_reprocess=True)
    return {"id": document_id, "status": "Queued", "queue_mode": mode}


@router.delete("/{document_id}")
async def delete_document(
    document_id: str,
    current_user: Dict[str, Any] = Depends(get_current_user),
):
    db = await get_db()
    user_id = current_user["id"]
    doc = await db.documents.find_one({"id": document_id, "user_id": user_id})
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    # Delete stored file
    path = Path(doc.get("storage_path", ""))
    if path.exists():
        try:
            path.unlink()
        except OSError:
            pass

    # Delete chunks, vectors, graph refs, summaries, document record
    await db.document_chunks.delete_many({"user_id": user_id, "document_id": document_id})
    await vector_store.delete_document(user_id, document_id)
    await cleanup_document_graph_refs(db, user_id, document_id)
    await db.summaries.delete_many(
        {"user_id": user_id, "summary_type": "document", "target_id": document_id}
    )
    await db.documents.delete_one({"id": document_id, "user_id": user_id})

    return {"deleted": True, "id": document_id}

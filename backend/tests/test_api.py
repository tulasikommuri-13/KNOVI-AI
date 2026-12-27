from __future__ import annotations

import io
import os
import tempfile
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated test environment BEFORE importing app
_TMP = tempfile.mkdtemp(prefix="knovi_test_")
os.environ["DATA_DIR"] = _TMP
os.environ["MONGODB_URI"] = ""
os.environ["REDIS_URL"] = ""
os.environ["GROQ_API_KEY"] = ""
os.environ["EMBEDDING_AUTO_DOWNLOAD"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-knovi-ai-unit-tests-123456"

from app.core.config import get_settings

get_settings.cache_clear()

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _register_and_auth(client: TestClient, email: str, name: str = "Test User"):
    resp = client.post(
        "/auth/register",
        json={"full_name": name, "email": email, "password": "SecurePassword#123"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    return data["access_token"], {"Authorization": f"Bearer {data['access_token']}"}, data["user"]["id"]


def _wait_for_doc(client: TestClient, doc_id: str, headers: dict, timeout: float = 15.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = client.get(f"/documents/{doc_id}/status", headers=headers)
        assert r.status_code == 200
        st = r.json()["status"]
        if st in ("Completed", "Failed"):
            return r.json()
        time.sleep(0.25)
    raise AssertionError(f"Document {doc_id} did not finish processing within {timeout}s")


def test_health_and_metrics(client: TestClient):
    h = client.get("/health")
    assert h.status_code == 200
    body = h.json()
    assert body["status"] == "ok"
    assert body["database"]["mode"] == "local_sqlite_fallback"
    assert body["llm"]["configured"] is False

    m = client.get("/metrics")
    assert m.status_code == 401
    assert m.headers.get("www-authenticate") == "Basic"


def test_auth_flow_and_protection(client: TestClient):
    # Protected endpoint rejects anonymous access
    assert client.get("/documents").status_code == 401
    assert client.get("/graph").status_code == 401

    token, headers, uid = _register_and_auth(client, "alice@knovi.app", "Alice")
    assert token

    # Duplicate register fails
    dup = client.post(
        "/auth/register",
        json={"full_name": "Alice 2", "email": "alice@knovi.app", "password": "SecurePassword#123"},
    )
    assert dup.status_code == 409

    # Login works
    bad = client.post("/auth/login", json={"email": "alice@knovi.app", "password": "wrong"})
    assert bad.status_code == 401
    good = client.post("/auth/login", json={"email": "alice@knovi.app", "password": "SecurePassword#123"})
    assert good.status_code == 200

    # /auth/me returns Alice
    me = client.get("/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["id"] == uid


def test_full_pipeline_search_rag_graph_and_isolation(client: TestClient):
    _, alice_h, _ = _register_and_auth(client, "alice_pipe@knovi.app", "Alice Pipe")
    _, bob_h, _ = _register_and_auth(client, "bob_pipe@knovi.app", "Bob Pipe")

    # Reject unsupported file type
    bad = client.post(
        "/documents/upload",
        files={"files": ("malware.exe", io.BytesIO(b"bad"), "application/octet-stream")},
        headers=alice_h,
    )
    assert bad.status_code == 400

    # Upload valid TXT document 1
    doc1 = (
        "Machine Learning and Neural Networks are core parts of Artificial Intelligence. "
        "KNOVI-AI uses FastAPI and Python to build a Knowledge Graph. "
        "Semantic Search relies on FAISS and Embeddings for vector similarity."
    ).encode("utf-8")
    up1 = client.post(
        "/documents/upload",
        files={"files": ("ai_overview.txt", io.BytesIO(doc1), "text/plain")},
        headers=alice_h,
    )
    assert up1.status_code == 202, up1.text
    doc1_id = up1.json()["uploaded"][0]["id"]

    # Upload valid MD document 2 sharing concepts for cross-document graph links
    doc2 = (
        "# Cloud Architecture\n\n"
        "The Knowledge Graph platform depends on MongoDB Atlas and Redis. "
        "FastAPI connects to Semantic Search and uses Groq for RAG question answering. "
        "Prometheus monitors FastAPI performance."
    ).encode("utf-8")
    up2 = client.post(
        "/documents/upload",
        files={"files": ("architecture.md", io.BytesIO(doc2), "text/markdown")},
        headers=alice_h,
    )
    assert up2.status_code == 202, up2.text
    doc2_id = up2.json()["uploaded"][0]["id"]

    # Wait for background processing
    st1 = _wait_for_doc(client, doc1_id, alice_h)
    st2 = _wait_for_doc(client, doc2_id, alice_h)
    assert st1["status"] == "Completed", st1
    assert st2["status"] == "Completed", st2
    assert st1["chunk_count"] >= 1
    assert st1["entity_count"] >= 1

    # Strict user isolation: Bob cannot see Alice's docs, graph, or search results
    assert client.get(f"/documents/{doc1_id}", headers=bob_h).status_code == 404
    assert len(client.get("/documents", headers=bob_h).json()["documents"]) == 0
    assert len(client.get("/graph", headers=bob_h).json()["nodes"]) == 0
    bob_search = client.post("/search/semantic", json={"query": "FastAPI"}, headers=bob_h)
    assert bob_search.json()["total"] == 0

    # Graph contains cross-document entities
    g = client.get("/graph", headers=alice_h).json()
    assert g["stats"]["total_nodes"] >= 3
    assert g["stats"]["total_edges"] >= 1

    # Manual graph CRUD & merge
    n1 = client.post(
        "/graph/nodes",
        json={"name": "Manual Concept Alpha", "category": "Technology", "description": "User added"},
        headers=alice_h,
    )
    assert n1.status_code == 201
    n1_id = n1.json()["id"]
    n2 = client.post(
        "/graph/nodes",
        json={"name": "Manual Concept Beta", "category": "Technology", "description": "User added"},
        headers=alice_h,
    )
    assert n2.status_code == 201
    n2_id = n2.json()["id"]

    rel = client.post(
        "/graph/relationships",
        json={"source_entity_id": n1_id, "target_entity_id": n2_id, "relationship_type": "uses"},
        headers=alice_h,
    )
    assert rel.status_code == 201
    rel_id = rel.json()["id"]

    path = client.get(f"/graph/path?source_id={n1_id}&target_id={n2_id}", headers=alice_h).json()
    assert path["found"] is True

    upd = client.put(f"/graph/nodes/{n1_id}", json={"description": "Updated desc"}, headers=alice_h)
    assert upd.status_code == 200
    assert upd.json()["description"] == "Updated desc"

    merged = client.post(
        "/graph/merge",
        json={"source_entity_id": n2_id, "target_entity_id": n1_id, "merged_name": "Manual Concept Merged"},
        headers=alice_h,
    )
    assert merged.status_code == 200
    assert merged.json()["entity"]["name"] == "Manual Concept Merged"

    # Semantic search returns grounded passage with real doc ID
    sr = client.post(
        "/search/semantic",
        json={"query": "How does Semantic Search work with vector similarity?"},
        headers=alice_h,
    )
    assert sr.status_code == 200
    assert sr.json()["total"] >= 1
    assert sr.json()["results"][0]["document_id"] in (doc1_id, doc2_id)

    # RAG chat returns grounded answer & real citations
    chat = client.post(
        "/chat",
        json={"message": "What database and framework does the architecture use?"},
        headers=alice_h,
    )
    assert chat.status_code == 200
    c_body = chat.json()
    assert c_body["assistant_message"]["sufficient_context"] is True
    assert len(c_body["assistant_message"]["citations"]) >= 1
    conv_id = c_body["conversation_id"]

    # History persistence
    hist = client.get(f"/chat/{conv_id}", headers=alice_h)
    assert hist.status_code == 200
    assert len(hist.json()["messages"]) == 2

    # Insights & cached summaries
    sum1 = client.post(
        "/insights/summaries",
        json={"summary_type": "document", "target_id": doc1_id},
        headers=alice_h,
    )
    assert sum1.status_code == 200
    assert sum1.json()["cached"] is False
    sum2 = client.post(
        "/insights/summaries",
        json={"summary_type": "document", "target_id": doc1_id},
        headers=alice_h,
    )
    assert sum2.status_code == 200
    assert sum2.json()["cached"] is True

    ins = client.get("/insights", headers=alice_h)
    assert ins.status_code == 200
    assert ins.json()["stats"]["completed_documents"] == 2

    # Dashboard stats reflect real DB values
    dash = client.get("/dashboard/stats", headers=alice_h)
    assert dash.status_code == 200
    assert dash.json()["totals"]["documents"] == 2

    # Cleanup manual node and document
    assert client.delete(f"/graph/nodes/{n1_id}", headers=alice_h).status_code == 200
    assert client.delete(f"/documents/{doc1_id}", headers=alice_h).status_code == 200
    assert client.get(f"/documents/{doc1_id}", headers=alice_h).status_code == 404
    # Audio transcribe honestly reports unconfigured Groq Whisper
    tr = client.post(
        "/audio/transcribe",
        files={"file": ("clip.webm", io.BytesIO(b"fake"), "audio/webm")},
        headers=alice_h,
    )
    assert tr.status_code == 503


def test_multiformat_extractors_pdf_docx_pptx():
    """Verify real extraction for PDF (PyMuPDF), DOCX (python-docx), and PPTX (python-pptx)."""
    import fitz
    from docx import Document as DocxDoc
    from pptx import Presentation
    from app.services.document_processing.extractor import extract_document

    tmp_dir = Path(_TMP)

    # 1. PDF
    pdf_path = tmp_dir / "sample.pdf"
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "KNOVI-AI builds Knowledge Graphs from PDF documents using FastAPI.")
    pdf.save(str(pdf_path))
    pdf.close()
    res_pdf = extract_document(pdf_path, "pdf")
    assert "Knowledge Graphs" in res_pdf.full_text
    assert res_pdf.page_count == 1

    # 2. DOCX
    docx_path = tmp_dir / "sample.docx"
    d = DocxDoc()
    d.add_heading("Research Overview", level=1)
    d.add_paragraph("Semantic Search uses FAISS vector similarity across embeddings.")
    d.save(str(docx_path))
    res_docx = extract_document(docx_path, "docx")
    assert "FAISS" in res_docx.full_text

    # 3. PPTX
    pptx_path = tmp_dir / "sample.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "Architecture"
    slide.placeholders[1].text = "MongoDB Atlas stores persistent user knowledge graphs."
    prs.save(str(pptx_path))
    res_pptx = extract_document(pptx_path, "pptx")
    assert "MongoDB Atlas" in res_pptx.full_text


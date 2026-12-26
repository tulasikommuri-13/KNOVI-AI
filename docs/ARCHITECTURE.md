# KNOVI-AI — Architecture & Scalability Notes

## Data Traceability Chain
```text
Document (documents)
  └── Chunks with page_number, section, char offsets (document_chunks)
        ├── Vectors persisted per user (data/faiss/<user_id>/index.faiss)
        ├── Entities with source_document_ids + supporting_passages (entities)
        └── Relationships with source_document_id + source_chunk_id + supporting_passage (relationships)
```

## 70+ Concurrent User Design
- **Non-blocking I/O:** FastAPI async routes + Motor async MongoDB driver with connection pooling (`minPoolSize=5`, `maxPoolSize=50`).
- **Background offloading:** Heavy ingestion (extraction, chunking, embedding, entity extraction) runs outside the request cycle via Celery + Redis (`MAX_CONCURRENT_JOBS` bounded semaphore in local mode).
- **LLM concurrency & resilience:** `asyncio.Semaphore(LLM_MAX_CONCURRENCY)` limits simultaneous Groq calls; retries with exponential backoff prevent thundering herds.
- **Caching & deduplication:** Summaries (`summaries`), TTS audio clips (`audio_cache`), and task deduplication guards prevent redundant compute.
- **Strict isolation:** Every DB query and vector index path is scoped to `user_id` derived from the verified JWT token.
- **Rate limiting:** `slowapi` enforces per-IP limits on auth and AI endpoints.
- **Observability:** Prometheus metrics exposed at `/metrics` with prebuilt Grafana dashboard in `monitoring/grafana/dashboard.json`, plus optional Langfuse LLM tracing.

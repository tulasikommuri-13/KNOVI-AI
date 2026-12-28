from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.core.config import get_settings

logger = logging.getLogger(__name__)

try:
    import faiss

    HAS_FAISS = True
except Exception:
    faiss = None
    HAS_FAISS = False


class EmbeddingProvider:
    """Loads sentence-transformers with local hashing fallback."""

    def __init__(self) -> None:
        self._model: Optional[Any] = None
        self._init_attempted = False
        self._provider_name = "uninitialized"
        self._dimension = 384
        self._lock = threading.RLock()

    def _ensure_loaded(self) -> None:
        if self._init_attempted:
            return

        with self._lock:
            if self._init_attempted:
                return

            self._init_attempted = True
            settings = get_settings()

            if settings.EMBEDDING_AUTO_DOWNLOAD:
                try:
                    from sentence_transformers import SentenceTransformer

                    model = SentenceTransformer(settings.EMBEDDING_MODEL)
                    dim = model.get_sentence_embedding_dimension()

                    self._model = model
                    self._dimension = int(dim)
                    self._provider_name = settings.EMBEDDING_MODEL

                    logger.info(
                        "Loaded SentenceTransformer model '%s' (dim=%d).",
                        self._provider_name,
                        self._dimension,
                    )
                    return

                except Exception as exc:
                    logger.warning(
                        "Could not load '%s' (%s). Using deterministic local vector fallback.",
                        settings.EMBEDDING_MODEL,
                        exc,
                    )

            self._dimension = 384
            self._provider_name = "local_ngram_hash_fallback"

    @property
    def provider_name(self) -> str:
        self._ensure_loaded()
        return self._provider_name

    @property
    def dimension(self) -> int:
        self._ensure_loaded()
        return self._dimension

    def _fallback_encode(self, texts: List[str]) -> np.ndarray:
        """Deterministic L2-normalized word and character trigram vectors."""

        stop = {
            "the", "and", "for", "that", "this", "with",
            "from", "are", "was", "were", "have", "has",
            "had", "not", "but", "what", "all", "can",
            "will", "into", "its", "their", "they", "them",
            "been", "being", "about", "which", "when",
            "where", "who", "how", "more", "some", "such",
            "only", "also", "than", "then", "there", "these",
            "those", "very", "just", "over", "each", "other",
            "may",
        }

        dim = self._dimension
        out = np.zeros((len(texts), dim), dtype=np.float32)

        for i, text in enumerate(texts):
            tokens = [
                t
                for t in re.findall(
                    r"[a-z0-9][a-z0-9+\-#_]{1,}",
                    (text or "").lower(),
                )
                if t not in stop
            ]

            if not tokens:
                continue

            tf: Dict[str, float] = {}

            for tok in tokens:
                tf[tok] = tf.get(tok, 0.0) + 1.5

                if len(tok) >= 4:
                    for j in range(len(tok) - 2):
                        tri = f"~{tok[j:j+3]}"
                        tf[tri] = tf.get(tri, 0.0) + 0.35

            for j in range(len(tokens) - 1):
                bi = f"{tokens[j]}_{tokens[j+1]}"
                tf[bi] = tf.get(bi, 0.0) + 1.2

            vec = np.zeros(dim, dtype=np.float32)

            for feat, weight in tf.items():
                digest = hashlib.blake2b(
                    feat.encode("utf-8"),
                    digest_size=8,
                ).digest()

                idx = int.from_bytes(
                    digest[:4],
                    "little",
                ) % dim

                sign = 1.0 if (digest[4] & 1) == 0 else -1.0

                vec[idx] += sign * (
                    1.0 + math.log1p(weight)
                )

            norm = float(np.linalg.norm(vec))

            if norm > 1e-8:
                out[i] = vec / norm

        return out

    def encode(self, texts: List[str]) -> np.ndarray:
        if not texts:
            return np.zeros(
                (0, self.dimension),
                dtype=np.float32,
            )

        self._ensure_loaded()

        if self._model is not None:
            vecs = self._model.encode(
                texts,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )

            return np.asarray(
                vecs,
                dtype=np.float32,
            )

        return self._fallback_encode(texts)


embedding_provider = EmbeddingProvider()


class UserVectorStore:
    """Thread-safe per-user FAISS vector store with automatic index recovery."""

    def __init__(self) -> None:
        self._locks: Dict[str, threading.RLock] = {}
        self._global_lock = threading.RLock()

    def _get_lock(self, user_id: str) -> threading.RLock:
        with self._global_lock:
            if user_id not in self._locks:
                self._locks[user_id] = threading.RLock()

            return self._locks[user_id]

    def _user_dir(self, user_id: str) -> Path:
        safe_id = re.sub(
            r"[^a-zA-Z0-9_\-]",
            "",
            user_id,
        )

        p = get_settings().faiss_path / safe_id
        p.mkdir(parents=True, exist_ok=True)

        return p

    def _paths(
        self,
        user_id: str,
    ) -> Tuple[Path, Path, Path]:
        d = self._user_dir(user_id)

        return (
            d / "index.faiss",
            d / "vectors.npy",
            d / "metadata.json",
        )

    def _load(
        self,
        user_id: str,
    ) -> Tuple[np.ndarray, List[Dict[str, Any]]]:

        _, vec_path, meta_path = self._paths(user_id)

        if not meta_path.exists() or not vec_path.exists():
            return np.zeros(
                (0, embedding_provider.dimension),
                dtype=np.float32,
            ), []

        try:
            metadata = json.loads(
                meta_path.read_text(encoding="utf-8")
            )

            vectors = np.load(
                str(vec_path)
            ).astype(np.float32)

            if vectors.shape[0] != len(metadata):
                return np.zeros(
                    (0, embedding_provider.dimension),
                    dtype=np.float32,
                ), []

            return vectors, metadata

        except Exception as exc:
            logger.warning(
                "Failed to load vector store for user %s: %s",
                user_id,
                exc,
            )

            return np.zeros(
                (0, embedding_provider.dimension),
                dtype=np.float32,
            ), []

    def _save(
        self,
        user_id: str,
        vectors: np.ndarray,
        metadata: List[Dict[str, Any]],
    ) -> None:

        faiss_path, vec_path, meta_path = self._paths(
            user_id
        )

        np.save(
            str(vec_path),
            vectors.astype(np.float32),
        )

        meta_path.write_text(
            json.dumps(metadata, ensure_ascii=False),
            encoding="utf-8",
        )

        if HAS_FAISS and vectors.shape[0] > 0:
            dim = vectors.shape[1]

            index = faiss.IndexFlatIP(dim)

            index.add(
                np.ascontiguousarray(
                    vectors,
                    dtype=np.float32,
                )
            )

            faiss.write_index(
                index,
                str(faiss_path),
            )

        elif faiss_path.exists():
            try:
                faiss_path.unlink()
            except OSError:
                pass

    def _upsert_document_chunks_sync(
        self,
        user_id: str,
        document_id: str,
        chunks: List[Dict[str, Any]],
    ) -> int:

        if not chunks:
            return 0

        texts = [c["text"] for c in chunks]

        new_vecs = embedding_provider.encode(texts)
        dim = new_vecs.shape[1]

        new_meta = [
            {
                "chunk_id": c["id"],
                "document_id": document_id,
                "document_name": c.get("document_name", ""),
                "page_number": c.get("page_number", 1),
                "section": c.get("section", ""),
                "text": c["text"],
                "provider": embedding_provider.provider_name,
            }
            for c in chunks
        ]

        with self._get_lock(user_id):

            existing_vecs, existing_meta = self._load(
                user_id
            )

            keep_indices = [
                i
                for i, m in enumerate(existing_meta)
                if m.get("document_id") != document_id
            ]

            if keep_indices and existing_vecs.shape[1] == dim:

                kept_vecs = existing_vecs[keep_indices]

                kept_meta = [
                    existing_meta[i]
                    for i in keep_indices
                ]

                combined_vecs = np.vstack(
                    [kept_vecs, new_vecs]
                )

                combined_meta = kept_meta + new_meta

            else:
                combined_vecs = new_vecs
                combined_meta = new_meta

            self._save(
                user_id,
                combined_vecs,
                combined_meta,
            )

        return len(new_meta)

    async def upsert_document_chunks(
        self,
        user_id: str,
        document_id: str,
        chunks: List[Dict[str, Any]],
    ) -> int:

        return await asyncio.to_thread(
            self._upsert_document_chunks_sync,
            user_id,
            document_id,
            chunks,
        )

    def _delete_document_sync(
        self,
        user_id: str,
        document_id: str,
    ) -> None:

        with self._get_lock(user_id):

            vecs, meta = self._load(user_id)

            if not meta:
                return

            keep = [
                i
                for i, m in enumerate(meta)
                if m.get("document_id") != document_id
            ]

            if len(keep) == len(meta):
                return

            if keep:
                self._save(
                    user_id,
                    vecs[keep],
                    [meta[i] for i in keep],
                )

            else:
                empty = np.zeros(
                    (0, embedding_provider.dimension),
                    dtype=np.float32,
                )

                self._save(user_id, empty, [])

    async def delete_document(
        self,
        user_id: str,
        document_id: str,
    ) -> None:

        await asyncio.to_thread(
            self._delete_document_sync,
            user_id,
            document_id,
        )

    def _search_sync(
        self,
        user_id: str,
        query: str,
        top_k: int = 8,
        document_ids: Optional[List[str]] = None,
        min_score: float = 0.0,
    ) -> List[Dict[str, Any]]:

        with self._get_lock(user_id):

            vecs, meta = self._load(user_id)

            if vecs.shape[0] == 0 or not meta:
                return []

            q_vec = embedding_provider.encode([query])

            if q_vec.shape[1] != vecs.shape[1]:
                return []

            faiss_path, _, _ = self._paths(user_id)

            search_k = min(
                vecs.shape[0],
                max(top_k * 5, 40),
            )

            if HAS_FAISS and faiss_path.exists():

                try:
                    index = faiss.read_index(
                        str(faiss_path)
                    )

                    scores_arr, idxs_arr = index.search(
                        np.ascontiguousarray(
                            q_vec,
                            dtype=np.float32,
                        ),
                        search_k,
                    )

                    pairs = [
                        (int(idx), float(score))
                        for idx, score in zip(
                            idxs_arr[0],
                            scores_arr[0],
                        )
                        if idx >= 0 and idx < len(meta)
                    ]

                except Exception:

                    sims = (
                        vecs @ q_vec[0]
                    ).astype(np.float32)

                    order = np.argsort(-sims)[:search_k]

                    pairs = [
                        (int(i), float(sims[i]))
                        for i in order
                    ]

            else:
                sims = (
                    vecs @ q_vec[0]
                ).astype(np.float32)

                order = np.argsort(-sims)[:search_k]

                pairs = [
                    (int(i), float(sims[i]))
                    for i in order
                ]

            doc_filter = (
                set(document_ids)
                if document_ids
                else None
            )

            results: List[Dict[str, Any]] = []

            for idx, score in pairs:

                item = meta[idx]

                if (
                    doc_filter
                    and item.get("document_id") not in doc_filter
                ):
                    continue

                if score < min_score:
                    continue

                results.append(
                    {
                        **item,
                        "score": round(
                            max(0.0, min(1.0, score)),
                            4,
                        ),
                    }
                )

                if len(results) >= top_k:
                    break

            return results

    async def search(
        self,
        user_id: str,
        query: str,
        top_k: int = 8,
        document_ids: Optional[List[str]] = None,
        min_score: float = 0.0,
    ) -> List[Dict[str, Any]]:

        from app.database.connection import get_db

        db = await get_db()

        chunks = await db.document_chunks.find(
            {"user_id": user_id}
        ).to_list(length=None)

        def search_with_recovery():

            with self._get_lock(user_id):

                vectors, metadata = self._load(user_id)

                stored_keys = {
                    (
                        m.get("document_id"),
                        m.get("chunk_id"),
                    )
                    for m in metadata
                }

                expected_keys = {
                    (
                        c["document_id"],
                        c["id"],
                    )
                    for c in chunks
                }

                provider = embedding_provider.provider_name

                needs_rebuild = (
                    stored_keys != expected_keys
                    or len(metadata) != len(chunks)
                    or vectors.ndim != 2
                    or vectors.shape[1] != embedding_provider.dimension
                    or any(
                        m.get("provider") != provider
                        for m in metadata
                    )
                )

                if needs_rebuild:

                    new_vectors = embedding_provider.encode(
                        [c["text"] for c in chunks]
                    )

                    new_metadata = [
                        {
                            "chunk_id": c["id"],
                            "document_id": c["document_id"],
                            "document_name": c.get(
                                "document_name", ""
                            ),
                            "page_number": c.get(
                                "page_number", 1
                            ),
                            "section": c.get("section", ""),
                            "text": c["text"],
                            "provider": provider,
                        }
                        for c in chunks
                    ]

                    self._save(
                        user_id,
                        new_vectors,
                        new_metadata,
                    )

                    logger.info(
                        "Restored vector index from stored document chunks: %d chunks",
                        len(chunks),
                    )

                return self._search_sync(
                    user_id,
                    query,
                    top_k,
                    document_ids,
                    min_score,
                )

        return await asyncio.to_thread(
            search_with_recovery
        )

    def _doc_centroid_sync(
        self,
        user_id: str,
        document_id: str,
    ) -> Optional[np.ndarray]:

        with self._get_lock(user_id):

            vecs, meta = self._load(user_id)

            idxs = [
                i
                for i, m in enumerate(meta)
                if m.get("document_id") == document_id
            ]

            if not idxs:
                return None

            mean_vec = vecs[idxs].mean(axis=0)

            norm = float(
                np.linalg.norm(mean_vec)
            )

            return (
                mean_vec / norm
                if norm > 1e-8
                else mean_vec
            )

    def get_all_document_centroids(
        self,
        user_id: str,
    ) -> Dict[str, np.ndarray]:

        with self._get_lock(user_id):

            vecs, meta = self._load(user_id)

            grouped: Dict[str, List[int]] = {}

            for i, m in enumerate(meta):
                did = m.get("document_id")

                if did:
                    grouped.setdefault(
                        did, []
                    ).append(i)

            centroids: Dict[str, np.ndarray] = {}

            for did, idxs in grouped.items():

                mv = vecs[idxs].mean(axis=0)

                n = float(
                    np.linalg.norm(mv)
                )

                centroids[did] = (
                    mv / n
                    if n > 1e-8
                    else mv
                )

            return centroids

    def status(self) -> Dict[str, Any]:

        return {
            "provider": embedding_provider.provider_name,
            "faiss_available": HAS_FAISS,
            "dimension": embedding_provider.dimension,
            "using_fallback": (
                embedding_provider.provider_name
                != get_settings().EMBEDDING_MODEL
            ),
        }


vector_store = UserVectorStore()

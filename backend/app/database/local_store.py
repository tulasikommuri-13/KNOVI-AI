from __future__ import annotations

import asyncio
import json
import logging
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


def _serialize_doc(doc: Dict[str, Any]) -> str:
    def _default(obj: Any) -> Any:
        if isinstance(obj, datetime):
            return obj.isoformat()
        return str(obj)

    return json.dumps(doc, default=_default, ensure_ascii=False)


def _match_value(doc_val: Any, cond: Any) -> bool:
    """Evaluate a Mongo-like filter value against a document field value."""
    if isinstance(cond, dict):
        for op, target in cond.items():
            if op == "$in":
                if isinstance(doc_val, list):
                    if not any(item in target for item in doc_val):
                        return False
                elif doc_val not in target:
                    return False
            elif op == "$nin":
                if isinstance(doc_val, list):
                    if any(item in target for item in doc_val):
                        return False
                elif doc_val in target:
                    return False
            elif op == "$ne":
                if doc_val == target:
                    return False
            elif op == "$eq":
                if doc_val != target:
                    return False
            elif op == "$gt":
                if doc_val is None or not (doc_val > target):
                    return False
            elif op == "$gte":
                if doc_val is None or not (doc_val >= target):
                    return False
            elif op == "$lt":
                if doc_val is None or not (doc_val < target):
                    return False
            elif op == "$lte":
                if doc_val is None or not (doc_val <= target):
                    return False
            elif op == "$regex":
                flags = re.IGNORECASE if "i" in str(cond.get("$options", "")) else 0
                if not isinstance(doc_val, str) or not re.search(target, doc_val, flags):
                    return False
            elif op == "$options":
                continue
            elif op == "$exists":
                exists = doc_val is not None
                if exists != bool(target):
                    return False
        return True

    if isinstance(doc_val, list):
        return cond in doc_val
    return doc_val == cond


def _matches_filter(doc: Dict[str, Any], flt: Optional[Dict[str, Any]]) -> bool:
    if not flt:
        return True
    for key, cond in flt.items():
        if key == "$or":
            if not any(_matches_filter(doc, sub) for sub in cond):
                return False
        elif key == "$and":
            if not all(_matches_filter(doc, sub) for sub in cond):
                return False
        else:
            # Support dotted paths
            cur: Any = doc
            for part in key.split("."):
                if isinstance(cur, dict) and part in cur:
                    cur = cur[part]
                else:
                    cur = None
                    break
            if not _match_value(cur, cond):
                return False
    return True


def _apply_update(doc: Dict[str, Any], update: Dict[str, Any]) -> Dict[str, Any]:
    out = json.loads(_serialize_doc(doc))
    if "$set" in update:
        for k, v in update["$set"].items():
            out[k] = v
    if "$unset" in update:
        for k in update["$unset"].keys():
            out.pop(k, None)
    if "$inc" in update:
        for k, v in update["$inc"].items():
            out[k] = (out.get(k) or 0) + v
    if "$addToSet" in update:
        for k, v in update["$addToSet"].items():
            lst = list(out.get(k) or [])
            if isinstance(v, dict) and "$each" in v:
                for item in v["$each"]:
                    if item not in lst:
                        lst.append(item)
            elif v not in lst:
                lst.append(v)
            out[k] = lst
    if "$push" in update:
        for k, v in update["$push"].items():
            lst = list(out.get(k) or [])
            if isinstance(v, dict) and "$each" in v:
                lst.extend(v["$each"])
            else:
                lst.append(v)
            out[k] = lst
    if "$pull" in update:
        for k, v in update["$pull"].items():
            lst = list(out.get(k) or [])
            if isinstance(v, dict):
                out[k] = [x for x in lst if not _matches_filter(x, v) if isinstance(x, dict)]
            else:
                out[k] = [x for x in lst if x != v]
    return out


class _InsertOneResult:
    def __init__(self, inserted_id: str) -> None:
        self.inserted_id = inserted_id


class _UpdateResult:
    def __init__(self, matched_count: int, modified_count: int) -> None:
        self.matched_count = matched_count
        self.modified_count = modified_count


class _DeleteResult:
    def __init__(self, deleted_count: int) -> None:
        self.deleted_count = deleted_count


class SQLiteCursor:
    """Async Mongo-like cursor over SQLite-backed documents."""

    def __init__(self, collection: "SQLiteCollection", flt: Optional[Dict[str, Any]]) -> None:
        self._collection = collection
        self._filter = flt or {}
        self._sort_spec: List[Tuple[str, int]] = []
        self._skip_val: int = 0
        self._limit_val: Optional[int] = None

    def sort(self, key_or_list: Any, direction: Optional[int] = None) -> "SQLiteCursor":
        if isinstance(key_or_list, list):
            self._sort_spec = list(key_or_list)
        else:
            self._sort_spec = [(str(key_or_list), int(direction or 1))]
        return self

    def skip(self, n: int) -> "SQLiteCursor":
        self._skip_val = max(0, int(n))
        return self

    def limit(self, n: int) -> "SQLiteCursor":
        self._limit_val = int(n) if n and n > 0 else None
        return self

    async def to_list(self, length: Optional[int] = None) -> List[Dict[str, Any]]:
        docs = await self._collection._load_matching(self._filter)
        for key, direction in reversed(self._sort_spec):
            reverse = direction < 0
            docs.sort(
                key=lambda d: (d.get(key) is None, str(d.get(key) or "") if isinstance(d.get(key), (dict, list)) else (d.get(key) or "")),
                reverse=reverse,
            )
        if self._skip_val:
            docs = docs[self._skip_val :]
        cap = self._limit_val
        if length is not None:
            cap = min(cap, length) if cap is not None else length
        if cap is not None:
            docs = docs[:cap]
        return docs


class SQLiteCollection:
    """Persistent async Mongo-compatible collection backed by SQLite."""

    def __init__(self, conn: sqlite3.Connection, lock: threading.RLock, name: str) -> None:
        self._conn = conn
        self._lock = lock
        self.name = name
        with self._lock:
            self._conn.execute(
                f"""
                CREATE TABLE IF NOT EXISTS "{self.name}" (
                    doc_id TEXT PRIMARY KEY,
                    user_id TEXT,
                    data TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                f'CREATE INDEX IF NOT EXISTS "idx_{self.name}_user" ON "{self.name}" (user_id)'
            )
            self._conn.commit()

    async def create_index(self, *args: Any, **kwargs: Any) -> str:
        return f"idx_{self.name}_auto"

    def _load_matching_sync(self, flt: Dict[str, Any]) -> List[Dict[str, Any]]:
        with self._lock:
            if "user_id" in flt and isinstance(flt["user_id"], str):
                cur = self._conn.execute(
                    f'SELECT data FROM "{self.name}" WHERE user_id = ?',
                    (flt["user_id"],),
                )
            elif "id" in flt and isinstance(flt["id"], str):
                cur = self._conn.execute(
                    f'SELECT data FROM "{self.name}" WHERE doc_id = ?',
                    (flt["id"],),
                )
            else:
                cur = self._conn.execute(f'SELECT data FROM "{self.name}"')
            rows = cur.fetchall()

        results: List[Dict[str, Any]] = []
        for (raw,) in rows:
            doc = json.loads(raw)
            if _matches_filter(doc, flt):
                results.append(doc)
        return results

    async def _load_matching(self, flt: Dict[str, Any]) -> List[Dict[str, Any]]:
        return await asyncio.to_thread(self._load_matching_sync, flt)

    async def insert_one(self, document: Dict[str, Any]) -> _InsertOneResult:
        doc = json.loads(_serialize_doc(document))
        doc_id = str(doc.get("id") or doc.get("_id") or uuid.uuid4())
        doc.setdefault("id", doc_id)
        doc["_id"] = doc_id
        user_id = doc.get("user_id")
        payload = _serialize_doc(doc)

        def _exec() -> None:
            with self._lock:
                self._conn.execute(
                    f'INSERT OR REPLACE INTO "{self.name}" (doc_id, user_id, data) VALUES (?, ?, ?)',
                    (doc_id, user_id, payload),
                )
                self._conn.commit()

        await asyncio.to_thread(_exec)
        return _InsertOneResult(doc_id)

    async def insert_many(self, documents: List[Dict[str, Any]]) -> List[str]:
        ids: List[str] = []
        rows = []
        for raw_doc in documents:
            doc = json.loads(_serialize_doc(raw_doc))
            doc_id = str(doc.get("id") or doc.get("_id") or uuid.uuid4())
            doc.setdefault("id", doc_id)
            doc["_id"] = doc_id
            ids.append(doc_id)
            rows.append((doc_id, doc.get("user_id"), _serialize_doc(doc)))

        def _exec() -> None:
            with self._lock:
                self._conn.executemany(
                    f'INSERT OR REPLACE INTO "{self.name}" (doc_id, user_id, data) VALUES (?, ?, ?)',
                    rows,
                )
                self._conn.commit()

        if rows:
            await asyncio.to_thread(_exec)
        return ids

    async def find_one(self, flt: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        docs = await self._load_matching(flt or {})
        return docs[0] if docs else None

    def find(self, flt: Optional[Dict[str, Any]] = None, projection: Optional[Dict[str, Any]] = None) -> SQLiteCursor:
        return SQLiteCursor(self, flt)

    async def update_one(
        self,
        flt: Dict[str, Any],
        update: Dict[str, Any],
        upsert: bool = False,
    ) -> _UpdateResult:
        def _exec() -> _UpdateResult:
            with self._lock:
                matches = self._load_matching_sync(flt)
                if not matches:
                    if upsert:
                        base = {k: v for k, v in flt.items() if not k.startswith("$") and not isinstance(v, dict)}
                        new_doc = _apply_update(base, update)
                        doc_id = str(new_doc.get("id") or new_doc.get("_id") or uuid.uuid4())
                        new_doc.setdefault("id", doc_id)
                        new_doc["_id"] = doc_id
                        self._conn.execute(
                            f'INSERT OR REPLACE INTO "{self.name}" (doc_id, user_id, data) VALUES (?, ?, ?)',
                            (doc_id, new_doc.get("user_id"), _serialize_doc(new_doc)),
                        )
                        self._conn.commit()
                        return _UpdateResult(0, 1)
                    return _UpdateResult(0, 0)

                doc = matches[0]
                updated = _apply_update(doc, update)
                doc_id = str(updated.get("id") or updated.get("_id"))
                self._conn.execute(
                    f'INSERT OR REPLACE INTO "{self.name}" (doc_id, user_id, data) VALUES (?, ?, ?)',
                    (doc_id, updated.get("user_id"), _serialize_doc(updated)),
                )
                self._conn.commit()
                return _UpdateResult(1, 1)

        return await asyncio.to_thread(_exec)

    async def update_many(self, flt: Dict[str, Any], update: Dict[str, Any]) -> _UpdateResult:
        def _exec() -> _UpdateResult:
            with self._lock:
                matches = self._load_matching_sync(flt)
                for doc in matches:
                    updated = _apply_update(doc, update)
                    doc_id = str(updated.get("id") or updated.get("_id"))
                    self._conn.execute(
                        f'INSERT OR REPLACE INTO "{self.name}" (doc_id, user_id, data) VALUES (?, ?, ?)',
                        (doc_id, updated.get("user_id"), _serialize_doc(updated)),
                    )
                if matches:
                    self._conn.commit()
                return _UpdateResult(len(matches), len(matches))

        return await asyncio.to_thread(_exec)

    async def delete_one(self, flt: Dict[str, Any]) -> _DeleteResult:
        def _exec() -> _DeleteResult:
            with self._lock:
                matches = self._load_matching_sync(flt)
                if not matches:
                    return _DeleteResult(0)
                doc_id = str(matches[0].get("id") or matches[0].get("_id"))
                self._conn.execute(
                    f'DELETE FROM "{self.name}" WHERE doc_id = ?',
                    (doc_id,),
                )
                self._conn.commit()
                return _DeleteResult(1)

        return await asyncio.to_thread(_exec)

    async def delete_many(self, flt: Dict[str, Any]) -> _DeleteResult:
        def _exec() -> _DeleteResult:
            with self._lock:
                matches = self._load_matching_sync(flt)
                if not matches:
                    return _DeleteResult(0)
                ids = [(str(d.get("id") or d.get("_id")),) for d in matches]
                self._conn.executemany(
                    f'DELETE FROM "{self.name}" WHERE doc_id = ?',
                    ids,
                )
                self._conn.commit()
                return _DeleteResult(len(ids))

        return await asyncio.to_thread(_exec)

    async def count_documents(self, flt: Optional[Dict[str, Any]] = None) -> int:
        matches = await self._load_matching(flt or {})
        return len(matches)


class SQLiteDocumentDatabase:
    """Mongo-like async database interface backed by a persistent local SQLite file."""

    COLLECTIONS = [
        "users",
        "documents",
        "document_chunks",
        "entities",
        "relationships",
        "knowledge_graphs",
        "topics",
        "summaries",
        "conversations",
        "chat_messages",
        "search_history",
        "audio_cache",
        "activity_logs",
    ]

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._collections: Dict[str, SQLiteCollection] = {}
        for name in self.COLLECTIONS:
            self._collections[name] = SQLiteCollection(self._conn, self._lock, name)
        logger.info("Local persistent SQLite document store ready at %s", self.db_path)

    def __getattr__(self, name: str) -> SQLiteCollection:
        if name.startswith("_"):
            raise AttributeError(name)
        if name not in self._collections:
            self._collections[name] = SQLiteCollection(self._conn, self._lock, name)
        return self._collections[name]

    def close(self) -> None:
        with self._lock:
            self._conn.close()

from __future__ import annotations

import logging
from typing import Any, Dict, Optional

from app.core.config import get_settings
from app.database.local_store import SQLiteDocumentDatabase

logger = logging.getLogger(__name__)


class DatabaseManager:
    """Manages MongoDB Atlas (primary) with explicit persistent SQLite fallback."""

    def __init__(self) -> None:
        self._mongo_client: Optional[Any] = None
        self._db: Optional[Any] = None
        self._mode: str = "uninitialized"
        self._error: Optional[str] = None

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def last_error(self) -> Optional[str]:
        return self._error

    async def connect(self) -> Any:
        if self._db is not None:
            return self._db

        settings = get_settings()
        if settings.atlas_configured:
            try:
                from motor.motor_asyncio import AsyncIOMotorClient

                client = AsyncIOMotorClient(
                    settings.MONGODB_URI,
                    minPoolSize=settings.MONGODB_MIN_POOL_SIZE,
                    maxPoolSize=settings.MONGODB_MAX_POOL_SIZE,
                    serverSelectionTimeoutMS=8000,
                )
                await client.admin.command("ping")
                self._mongo_client = client
                self._db = client[settings.MONGODB_DB_NAME]
                self._mode = "mongodb_atlas"
                self._error = None
                await self._ensure_indexes(self._db)
                logger.info("Connected to MongoDB Atlas database '%s'.", settings.MONGODB_DB_NAME)
                return self._db
            except Exception as exc:
                self._error = str(exc)
                logger.warning(
                    "MongoDB Atlas connection failed (%s). Falling back to local persistent SQLite store.",
                    exc,
                )

        # Persistent local SQLite document store fallback
        db_file = settings.data_path / "knovi_local.db"
        self._db = SQLiteDocumentDatabase(db_file)
        self._mode = "local_sqlite_fallback"
        return self._db

    async def _ensure_indexes(self, db: Any) -> None:
        """Create indexes for fast user-isolated queries and deduplication."""
        try:
            await db.users.create_index("email", unique=True)
            await db.users.create_index("id", unique=True)
            await db.documents.create_index([("user_id", 1), ("created_at", -1)])
            await db.documents.create_index([("user_id", 1), ("content_hash", 1)])
            await db.document_chunks.create_index([("user_id", 1), ("document_id", 1), ("chunk_index", 1)])
            await db.entities.create_index([("user_id", 1), ("normalized_name", 1)])
            await db.entities.create_index([("user_id", 1), ("category", 1)])
            await db.relationships.create_index([("user_id", 1), ("source_entity_id", 1)])
            await db.relationships.create_index([("user_id", 1), ("target_entity_id", 1)])
            await db.summaries.create_index([("user_id", 1), ("summary_type", 1), ("target_id", 1)])
            await db.conversations.create_index([("user_id", 1), ("updated_at", -1)])
            await db.chat_messages.create_index([("user_id", 1), ("conversation_id", 1), ("created_at", 1)])
            await db.search_history.create_index([("user_id", 1), ("created_at", -1)])
            await db.activity_logs.create_index([("user_id", 1), ("created_at", -1)])
            await db.audio_cache.create_index([("user_id", 1), ("cache_key", 1)], unique=True)
        except Exception as exc:
            logger.warning("Index creation warning: %s", exc)

    async def close(self) -> None:
        if self._mongo_client is not None:
            self._mongo_client.close()
            self._mongo_client = None
        elif isinstance(self._db, SQLiteDocumentDatabase):
            self._db.close()
        self._db = None
        self._mode = "uninitialized"

    async def status(self) -> Dict[str, Any]:
        settings = get_settings()
        return {
            "mode": self._mode,
            "atlas_configured": settings.atlas_configured,
            "database_name": settings.MONGODB_DB_NAME if self._mode == "mongodb_atlas" else "knovi_local.db",
            "connected": self._db is not None,
            "error": self._error,
        }


db_manager = DatabaseManager()


async def get_db() -> Any:
    return await db_manager.connect()

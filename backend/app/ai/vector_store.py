"""向量存储：默认写入本地 chunk_vector 表；配置 QDRANT_URL 后切 Qdrant。"""

from __future__ import annotations

import logging
import math
from typing import Protocol

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import ChunkVector, WorldChunk

logger = logging.getLogger(__name__)


class VectorStore(Protocol):
    async def upsert(
        self, db: AsyncSession, project_id: int, version: int, items: list[tuple[int, list[float]]]
    ) -> None: ...

    async def search(
        self,
        db: AsyncSession,
        project_id: int,
        version: int,
        query_vector: list[float],
        limit: int,
    ) -> list[tuple[int, float]]: ...

    async def delete_project(self, db: AsyncSession, project_id: int) -> None: ...


def _cosine(left: list[float], right: list[float]) -> float:
    if not left or not right:
        return 0.0
    size = min(len(left), len(right))
    dot = sum(left[index] * right[index] for index in range(size))
    left_norm = math.sqrt(sum(value * value for value in left[:size]))
    right_norm = math.sqrt(sum(value * value for value in right[:size]))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return dot / (left_norm * right_norm)


class LocalVectorStore:
    """SQLite/MySQL 内存储向量，适合单机与测试。"""

    async def upsert(
        self, db: AsyncSession, project_id: int, version: int, items: list[tuple[int, list[float]]]
    ) -> None:
        await db.execute(
            delete(ChunkVector).where(
                ChunkVector.project_id == project_id, ChunkVector.index_version == version
            )
        )
        for chunk_id, vector in items:
            db.add(
                ChunkVector(
                    chunk_id=chunk_id,
                    project_id=project_id,
                    index_version=version,
                    vector=vector,
                )
            )
        await db.flush()

    async def search(
        self,
        db: AsyncSession,
        project_id: int,
        version: int,
        query_vector: list[float],
        limit: int,
    ) -> list[tuple[int, float]]:
        rows = (
            await db.execute(
                select(ChunkVector.chunk_id, ChunkVector.vector)
                .join(WorldChunk, WorldChunk.id == ChunkVector.chunk_id)
                .where(
                    ChunkVector.project_id == project_id,
                    ChunkVector.index_version == version,
                    WorldChunk.enabled.is_(True),
                )
            )
        ).all()
        scored = [(chunk_id, _cosine(query_vector, vector)) for chunk_id, vector in rows]
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:limit]

    async def delete_project(self, db: AsyncSession, project_id: int) -> None:
        await db.execute(delete(ChunkVector).where(ChunkVector.project_id == project_id))


class QdrantVectorStore:
    """Qdrant 单 collection + payload 过滤，索引版本通过 payload.version 隔离。"""

    def __init__(self) -> None:
        from qdrant_client import AsyncQdrantClient

        self._client = AsyncQdrantClient(url=settings.qdrant_url)
        self._collection = settings.qdrant_collection
        self._dim = settings.embedding_dim
        self._ready = False

    async def _ensure(self) -> None:
        if self._ready:
            return
        from qdrant_client import models

        exists = await self._client.collection_exists(self._collection)
        if not exists:
            await self._client.create_collection(
                collection_name=self._collection,
                vectors_config=models.VectorParams(
                    size=self._dim, distance=models.Distance.COSINE
                ),
            )
        self._ready = True

    async def upsert(
        self, db: AsyncSession, project_id: int, version: int, items: list[tuple[int, list[float]]]
    ) -> None:
        from qdrant_client import models

        await self._ensure()
        if items:
            self._dim = len(items[0][1])
        await self._client.delete(
            collection_name=self._collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="project_id", match=models.MatchValue(value=project_id)
                        ),
                        models.FieldCondition(
                            key="version", match=models.MatchValue(value=version)
                        ),
                    ]
                )
            ),
        )
        await self._client.upsert(
            collection_name=self._collection,
            points=[
                models.PointStruct(
                    id=chunk_id,
                    vector=vector,
                    payload={"project_id": project_id, "version": version},
                )
                for chunk_id, vector in items
            ],
        )

    async def search(
        self,
        db: AsyncSession,
        project_id: int,
        version: int,
        query_vector: list[float],
        limit: int,
    ) -> list[tuple[int, float]]:
        from qdrant_client import models

        await self._ensure()
        result = await self._client.query_points(
            collection_name=self._collection,
            query=query_vector,
            query_filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="project_id", match=models.MatchValue(value=project_id)
                    ),
                    models.FieldCondition(key="version", match=models.MatchValue(value=version)),
                ]
            ),
            limit=limit,
            with_payload=False,
        )
        return [(int(point.id), float(point.score)) for point in result.points]

    async def delete_project(self, db: AsyncSession, project_id: int) -> None:
        from qdrant_client import models

        await self._ensure()
        await self._client.delete(
            collection_name=self._collection,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="project_id", match=models.MatchValue(value=project_id)
                        )
                    ]
                )
            ),
        )


_store: VectorStore | None = None


def get_vector_store() -> VectorStore:
    global _store
    if _store is None:
        _store = QdrantVectorStore() if settings.qdrant_url else LocalVectorStore()
    return _store

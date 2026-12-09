"""世界知识切片与向量数据访问层。"""

from __future__ import annotations

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ChunkVector, WorldChunk


async def replace_for_material(
    db: AsyncSession,
    material_id: int,
    project_id: int,
    category: str,
    chunks: list[dict],
) -> list[WorldChunk]:
    old_ids = select(WorldChunk.id).where(WorldChunk.material_id == material_id)
    await db.execute(delete(ChunkVector).where(ChunkVector.chunk_id.in_(old_ids)))
    await db.execute(delete(WorldChunk).where(WorldChunk.material_id == material_id))

    created: list[WorldChunk] = []
    for index, chunk in enumerate(chunks, start=1):
        row = WorldChunk(
            material_id=material_id,
            project_id=project_id,
            seq=index,
            content=chunk["content"],
            token_count=chunk["token_count"],
            category=category,
            related_characters=[],
            importance=3,
            index_version=0,
            enabled=True,
        )
        db.add(row)
        created.append(row)
    await db.flush()
    return created


async def get(db: AsyncSession, chunk_id: int) -> WorldChunk | None:
    return await db.get(WorldChunk, chunk_id)


async def list_by_material(db: AsyncSession, material_id: int) -> list[WorldChunk]:
    result = await db.scalars(
        select(WorldChunk)
        .where(WorldChunk.material_id == material_id)
        .order_by(WorldChunk.seq)
    )
    return list(result)


async def list_enabled_by_project(db: AsyncSession, project_id: int) -> list[WorldChunk]:
    result = await db.scalars(
        select(WorldChunk)
        .where(WorldChunk.project_id == project_id, WorldChunk.enabled.is_(True))
        .order_by(WorldChunk.id)
    )
    return list(result)


async def list_by_ids(db: AsyncSession, chunk_ids: list[int]) -> list[WorldChunk]:
    if not chunk_ids:
        return []
    result = await db.scalars(select(WorldChunk).where(WorldChunk.id.in_(chunk_ids)))
    return list(result)


async def delete_by_material(db: AsyncSession, material_id: int) -> None:
    old_ids = select(WorldChunk.id).where(WorldChunk.material_id == material_id)
    await db.execute(delete(ChunkVector).where(ChunkVector.chunk_id.in_(old_ids)))
    await db.execute(delete(WorldChunk).where(WorldChunk.material_id == material_id))


async def delete_vectors_for_chunk(db: AsyncSession, chunk_id: int) -> None:
    await db.execute(delete(ChunkVector).where(ChunkVector.chunk_id == chunk_id))


async def mark_indexed(db: AsyncSession, chunk_ids: list[int], version: int) -> None:
    if not chunk_ids:
        return
    await db.execute(
        update(WorldChunk)
        .where(WorldChunk.id.in_(chunk_ids))
        .values(index_version=version)
    )
    await db.flush()

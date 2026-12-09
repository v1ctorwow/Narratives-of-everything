"""世界观素材数据访问层。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import WorldMaterial


async def create(
    db: AsyncSession,
    project_id: int,
    title: str,
    category: str,
    source_type: str,
    file_url: str,
) -> WorldMaterial:
    material = WorldMaterial(
        project_id=project_id,
        title=title,
        category=category,
        source_type=source_type,
        file_url=file_url,
        parse_status="pending",
    )
    db.add(material)
    await db.flush()
    return material


async def get(db: AsyncSession, material_id: int) -> WorldMaterial | None:
    return await db.get(WorldMaterial, material_id)


async def list_by_project(db: AsyncSession, project_id: int) -> list[WorldMaterial]:
    result = await db.scalars(
        select(WorldMaterial)
        .where(WorldMaterial.project_id == project_id)
        .order_by(WorldMaterial.id.desc())
    )
    return list(result)


async def delete(db: AsyncSession, material: WorldMaterial) -> None:
    await db.delete(material)

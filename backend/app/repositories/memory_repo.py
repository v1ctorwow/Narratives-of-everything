"""角色记忆数据访问层。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CharMemory


async def get(db: AsyncSession, memory_id: int) -> CharMemory | None:
    return await db.get(CharMemory, memory_id)


async def list_by_character_branch(
    db: AsyncSession, character_id: int, branch_id: int, limit: int = 100
) -> list[CharMemory]:
    result = await db.scalars(
        select(CharMemory)
        .where(CharMemory.character_id == character_id, CharMemory.branch_id == branch_id)
        .order_by(CharMemory.id.desc())
        .limit(limit)
    )
    return list(result)

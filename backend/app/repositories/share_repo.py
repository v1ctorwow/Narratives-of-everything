"""分享链接数据访问层。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ShareLink


async def create(
    db: AsyncSession,
    project_id: int,
    scope: str,
    target_id: int,
    token: str,
    expire_at,
) -> ShareLink:
    link = ShareLink(
        project_id=project_id,
        scope=scope,
        target_id=target_id,
        token=token,
        expire_at=expire_at,
    )
    db.add(link)
    await db.flush()
    return link


async def get_by_token(db: AsyncSession, token: str) -> ShareLink | None:
    return await db.scalar(select(ShareLink).where(ShareLink.token == token))


async def get(db: AsyncSession, link_id: int) -> ShareLink | None:
    return await db.get(ShareLink, link_id)


async def list_by_project(db: AsyncSession, project_id: int) -> list[ShareLink]:
    result = await db.scalars(
        select(ShareLink)
        .where(ShareLink.project_id == project_id)
        .order_by(ShareLink.id.desc())
    )
    return list(result)


async def delete(db: AsyncSession, link: ShareLink) -> None:
    await db.delete(link)

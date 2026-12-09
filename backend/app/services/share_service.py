"""只读分享：创建/撤销分享链接，按 token 返回只读数据。"""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.models import Character, Project, ShareLink, StorySession, User
from app.repositories import share_repo, story_repo
from app.schemas import ShareLinkIn
from app.services import project_service, story_service


def serialize_link(link: ShareLink) -> dict[str, Any]:
    return {
        "id": link.id,
        "project_id": link.project_id,
        "scope": link.scope,
        "target_id": link.target_id,
        "token": link.token,
        "url": f"/share/{link.token}",
        "expire_at": link.expire_at.isoformat() if link.expire_at else None,
        "created_at": link.created_at.isoformat() if link.created_at else None,
    }


async def create_link(
    db: AsyncSession, user: User, project_id: int, payload: ShareLinkIn
) -> dict[str, Any]:
    await project_service.ensure_access(db, user, project_id, "editor")
    target_id = project_id if payload.scope == "project" else payload.target_id
    if payload.scope == "session":
        session = await db.get(StorySession, payload.target_id)
        if session is None or session.project_id != project_id:
            raise ApiError(20001, "会话不存在")
    expire_at = None
    if payload.expire_days:
        expire_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(
            days=payload.expire_days
        )
    link = await share_repo.create(
        db, project_id, payload.scope, target_id, secrets.token_hex(16), expire_at
    )
    await db.commit()
    await db.refresh(link)
    return serialize_link(link)


async def list_links(db: AsyncSession, user: User, project_id: int) -> list[dict[str, Any]]:
    await project_service.ensure_access(db, user, project_id, "editor")
    links = await share_repo.list_by_project(db, project_id)
    return [serialize_link(link) for link in links]


async def revoke_link(db: AsyncSession, user: User, link_id: int) -> None:
    link = await share_repo.get(db, link_id)
    if link is None:
        raise ApiError(20001, "分享链接不存在")
    await project_service.ensure_access(db, user, link.project_id, "editor")
    await share_repo.delete(db, link)
    await db.commit()


async def resolve(db: AsyncSession, token: str) -> dict[str, Any]:
    link = await share_repo.get_by_token(db, token)
    if link is None:
        raise ApiError(20001, "分享链接不存在")
    if link.expire_at is not None:
        now = datetime.now(UTC).replace(tzinfo=None)
        if now > link.expire_at:
            raise ApiError(30001, "分享链接已过期")
    project = await db.get(Project, link.project_id)
    if project is None:
        raise ApiError(20001, "项目不存在")

    if link.scope == "project":
        sessions = await story_repo.list_sessions(db, project.id)
        return {
            "scope": "project",
            "project": {"id": project.id, "name": project.name},
            "sessions": [story_service.serialize_session(item) for item in sessions],
        }

    session = await db.get(StorySession, link.target_id)
    if session is None or session.project_id != project.id:
        raise ApiError(20001, "会话不存在")
    branches = await story_repo.list_branches(db, session.id)
    main = next((branch for branch in branches if branch.is_main), branches[0] if branches else None)
    names = {
        char.id: char.name
        for char in (
            await db.scalars(select(Character).where(Character.project_id == project.id))
        ).all()
    }
    nodes = await story_repo.list_nodes(db, main.id) if main else []
    stats = await story_repo.session_stats(db, session.id, main.id if main else None)
    return {
        "scope": "session",
        "project": {"id": project.id, "name": project.name},
        "session": story_service.serialize_session(session),
        "branch": story_service.serialize_branch(main) if main else None,
        "branches": [story_service.serialize_branch(branch) for branch in branches],
        "nodes": [story_service.serialize_node(node, names) for node in nodes],
        "stats": stats,
        "expire_at": link.expire_at.isoformat() if link.expire_at else None,
    }

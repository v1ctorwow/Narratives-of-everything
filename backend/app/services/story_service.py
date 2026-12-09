"""剧情推演业务层：会话生命周期、轮次受理、分支树与统计。"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.types import Command
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.session_graph import session_graph, thread_config
from app.core.errors import ApiError
from app.db.base import async_session_factory
from app.db.models import Character, StoryBranch, StoryNode, StorySession, User
from app.repositories import story_repo
from app.schemas import SessionIn
from app.services import project_service, tasks
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)


def serialize_session(session: StorySession) -> dict:
    return {
        "id": session.id,
        "project_id": session.project_id,
        "name": session.name,
        "mode": session.mode,
        "status": session.status,
        "max_rounds": session.max_rounds,
        "settings": session.settings or {},
        "created_at": session.created_at.isoformat() if session.created_at else None,
    }


def serialize_branch(branch: StoryBranch) -> dict:
    return {
        "id": branch.id,
        "session_id": branch.session_id,
        "parent_branch_id": branch.parent_branch_id,
        "fork_node_id": branch.fork_node_id,
        "name": branch.name,
        "scene": branch.scene or "",
        "is_main": branch.is_main,
    }


def serialize_node(node: StoryNode, names: dict[int, str] | None = None) -> dict:
    return {
        "id": node.id,
        "session_id": node.session_id,
        "branch_id": node.branch_id,
        "parent_node_id": node.parent_node_id,
        "round": node.round,
        "seq": node.seq,
        "node_type": node.node_type,
        "speaker_type": node.speaker_type,
        "speaker_id": node.speaker_id,
        "speaker_name": (names or {}).get(node.speaker_id) if node.speaker_id else None,
        "content": node.content,
        "payload": node.payload or {},
        "visibility": node.visibility,
    }


async def _get_session(db: AsyncSession, user: User, session_id: int, min_role: str) -> StorySession:
    session = await story_repo.get_session(db, session_id)
    if session is None:
        raise ApiError(20001, "会话不存在")
    await project_service.ensure_access(db, user, session.project_id, min_role)
    return session


async def _get_branch(db: AsyncSession, session: StorySession, branch_id: int) -> StoryBranch:
    branch = await story_repo.get_branch(db, branch_id)
    if branch is None or branch.session_id != session.id:
        raise ApiError(20001, "分支不存在")
    return branch


async def _character_ids(db: AsyncSession, project_id: int) -> list[int]:
    result = await db.scalars(
        select(Character.id).where(Character.project_id == project_id, Character.is_active.is_(True))
    )
    return list(result)


async def create_session(db: AsyncSession, user: User, payload: SessionIn) -> dict:
    await project_service.ensure_access(db, user, payload.project_id, "editor")
    char_ids = payload.character_ids or await _character_ids(db, payload.project_id)
    if payload.character_ids:
        valid = set(await _character_ids(db, payload.project_id))
        unknown = [cid for cid in char_ids if cid not in valid]
        if unknown:
            raise ApiError(20002, f"角色不属于该项目或已停用: {unknown}")
    session = await story_repo.create_session(
        db,
        payload.project_id,
        payload.name,
        payload.mode,
        payload.max_rounds,
        {
            "scene": payload.initial_scene,
            "character_ids": char_ids,
            "max_chars_per_round": payload.max_chars_per_round,
        },
    )
    await db.commit()
    return serialize_session(session)


async def list_sessions(db: AsyncSession, user: User, project_id: int) -> list[dict]:
    await project_service.ensure_access(db, user, project_id)
    sessions = await story_repo.list_sessions(db, project_id)
    return [serialize_session(s) for s in sessions]


async def get_session(db: AsyncSession, user: User, session_id: int) -> dict:
    session = await _get_session(db, user, session_id, "viewer")
    return serialize_session(session)


async def delete_session(db: AsyncSession, user: User, session_id: int) -> None:
    session = await _get_session(db, user, session_id, "owner")
    await story_repo.delete_session(db, session)
    await db.commit()


async def start_session(db: AsyncSession, user: User, session_id: int) -> dict:
    session = await _get_session(db, user, session_id, "editor")
    if session.status == "running":
        raise ApiError(30002)
    if session.status == "finished":
        raise ApiError(30001, "会话已结束，请新建会话")

    branch = await story_repo.get_main_branch(db, session_id)
    if branch is None:
        char_ids = list((session.settings or {}).get("character_ids", []))
        branch = await story_repo.create_branch(
            db,
            session_id,
            "主线",
            True,
            scene=str((session.settings or {}).get("scene", "")),
        )
        await story_repo.init_relations(db, session_id, branch.id, char_ids)

    session.status = "running"
    await db.commit()
    await ws_manager.publish(session_id, branch.id, "state", {"status": "running"})

    task_key = f"round:{branch.id}:1"
    branch_id = branch.id
    await tasks.submit_task(
        task_key,
        lambda: _run_session(session_id, branch_id, project_id=session.project_id, resume=False),
    )
    return {"task_id": task_key, "accepted": True, "branch_id": branch_id}


async def _run_session(
    session_id: int, branch_id: int, project_id: int, resume: bool
) -> None:
    config = thread_config(session_id, branch_id)
    try:
        if resume:
            snapshot = await session_graph.aget_state(config)
            # 只有存在待恢复的 interrupt 才能 resume；否则按当前进度重新起一轮
            has_checkpoint = bool(snapshot.interrupts)
        else:
            has_checkpoint = False

        if has_checkpoint:
            await session_graph.ainvoke(Command(resume={"action": "continue"}), config=config)
        else:
            # Checkpoint 丢失时从 MySQL 当前进度重建，保证可恢复
            async with async_session_factory() as db:
                current_round = await story_repo.max_round(db, branch_id)
                session = await story_repo.get_session(db, session_id)
            if session is None:
                return
            await session_graph.ainvoke(
                {
                    "session_id": session_id,
                    "branch_id": branch_id,
                    "project_id": project_id,
                    "mode": session.mode,
                    "max_rounds": session.max_rounds,
                    "round": current_round,
                    "status": session.status,
                },
                config=config,
            )
    except Exception as exc:  # 任务异常要推给前端并落日志
        logger.exception("推演任务失败 session=%s branch=%s", session_id, branch_id)
        await ws_manager.publish(
            session_id, branch_id, "error", {"code": 50000, "message": str(exc)[:200]}
        )


async def next_round(db: AsyncSession, user: User, session_id: int, branch_id: int) -> dict:
    session = await _get_session(db, user, session_id, "editor")
    branch = await _get_branch(db, session, branch_id)
    if session.status == "finished":
        raise ApiError(30001, "会话已结束")

    current_round = await story_repo.max_round(db, branch.id)
    if current_round >= session.max_rounds:
        session.status = "finished"
        await db.commit()
        raise ApiError(30001, "已达到最大轮次")

    task_key = f"round:{branch.id}:{current_round + 1}"
    if tasks.is_branch_running(branch.id) or tasks.is_running(task_key):
        raise ApiError(30004)

    if session.status == "paused":
        session.status = "running"
        await db.commit()
        await ws_manager.publish(session_id, branch.id, "state", {"status": "running"})

    project_id = session.project_id
    await tasks.submit_task(
        task_key,
        lambda: _run_session(session_id, branch.id, project_id=project_id, resume=True),
    )
    return {"task_id": task_key, "accepted": True}


async def pause_session(db: AsyncSession, user: User, session_id: int, branch_id: int) -> dict:
    session = await _get_session(db, user, session_id, "editor")
    await _get_branch(db, session, branch_id)
    if session.status != "running":
        raise ApiError(30001, "当前状态不可暂停")
    session.status = "paused"
    await db.commit()
    await ws_manager.publish(session_id, branch_id, "state", {"status": "paused"})
    return {"status": "paused"}


async def stop_session(db: AsyncSession, user: User, session_id: int, branch_id: int) -> dict:
    session = await _get_session(db, user, session_id, "editor")
    await _get_branch(db, session, branch_id)
    session.status = "finished"
    await db.commit()
    await ws_manager.publish(session_id, branch_id, "state", {"status": "finished"})
    return {"status": "finished"}


async def list_branches(db: AsyncSession, user: User, session_id: int) -> list[dict]:
    await _get_session(db, user, session_id, "viewer")
    branches = await story_repo.list_branches(db, session_id)
    return [serialize_branch(b) for b in branches]


async def get_tree(
    db: AsyncSession, user: User, session_id: int, branch_id: int | None = None
) -> dict:
    session = await _get_session(db, user, session_id, "viewer")
    branches = await story_repo.list_branches(db, session_id)
    target = branch_id
    if target is None:
        main = await story_repo.get_main_branch(db, session.id)
        target = main.id if main else None
    names = {
        char.id: char.name
        for char in (
            await db.scalars(select(Character).where(Character.project_id == session.project_id))
        ).all()
    }
    nodes = await story_repo.list_nodes(db, target) if target else []
    return {
        "branches": [serialize_branch(b) for b in branches],
        "nodes": [serialize_node(n, names) for n in nodes],
    }


async def get_relations(
    db: AsyncSession, user: User, session_id: int, branch_id: int
) -> list[dict[str, Any]]:
    session = await _get_session(db, user, session_id, "viewer")
    await _get_branch(db, session, branch_id)
    relations = await story_repo.list_relations(db, branch_id)
    names = {
        char.id: char.name
        for char in (
            await db.scalars(select(Character).where(Character.project_id == session.project_id))
        ).all()
    }
    return [
        {
            "id": relation.id,
            "from_char_id": relation.from_char_id,
            "to_char_id": relation.to_char_id,
            "from_name": names.get(relation.from_char_id, str(relation.from_char_id)),
            "to_name": names.get(relation.to_char_id, str(relation.to_char_id)),
            "affinity": relation.affinity,
            "trust": relation.trust,
            "fear": relation.fear,
            "updated_round": relation.updated_round,
        }
        for relation in relations
    ]


async def get_graph(db: AsyncSession, user: User, session_id: int) -> dict[str, Any]:
    session = await _get_session(db, user, session_id, "viewer")
    branches = await story_repo.list_branches(db, session_id)
    counts = await story_repo.branch_node_counts(db, session_id)
    nodes = await story_repo.list_all_nodes(db, session_id)
    names = {
        char.id: char.name
        for char in (
            await db.scalars(select(Character).where(Character.project_id == session.project_id))
        ).all()
    }
    return {
        "branches": [
            {**serialize_branch(branch), "node_count": counts.get(branch.id, 0)}
            for branch in branches
        ],
        "nodes": [
            {
                "id": node.id,
                "branch_id": node.branch_id,
                "parent_node_id": node.parent_node_id,
                "round": node.round,
                "seq": node.seq,
                "node_type": node.node_type,
                "speaker_type": node.speaker_type,
                "speaker_name": names.get(node.speaker_id or 0),
                "content": node.content[:80],
                "visibility": node.visibility,
            }
            for node in nodes
        ],
    }


async def get_stats(
    db: AsyncSession, user: User, session_id: int, branch_id: int | None = None
) -> dict[str, Any]:
    session = await _get_session(db, user, session_id, "viewer")
    if branch_id is not None:
        await _get_branch(db, session, branch_id)
    return await story_repo.session_stats(db, session_id, branch_id)

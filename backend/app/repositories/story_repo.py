"""剧情会话、分支、节点与关系数据访问层。"""

from __future__ import annotations

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    CharacterRelation,
    LLMCallLog,
    StoryBranch,
    StoryNode,
    StorySession,
)


async def create_session(
    db: AsyncSession,
    project_id: int,
    name: str,
    mode: str,
    max_rounds: int,
    settings: dict[str, Any],
) -> StorySession:
    session = StorySession(
        project_id=project_id,
        name=name,
        mode=mode,
        max_rounds=max_rounds,
        settings=settings,
        status="init",
    )
    db.add(session)
    await db.flush()
    return session


async def get_session(db: AsyncSession, session_id: int) -> StorySession | None:
    return await db.get(StorySession, session_id)


async def list_sessions(db: AsyncSession, project_id: int) -> list[StorySession]:
    result = await db.scalars(
        select(StorySession)
        .where(StorySession.project_id == project_id)
        .order_by(StorySession.id.desc())
    )
    return list(result)


async def delete_session(db: AsyncSession, session: StorySession) -> None:
    await db.delete(session)


async def create_branch(
    db: AsyncSession,
    session_id: int,
    name: str,
    is_main: bool,
    parent_branch_id: int | None = None,
    fork_node_id: int | None = None,
) -> StoryBranch:
    branch = StoryBranch(
        session_id=session_id,
        name=name,
        is_main=is_main,
        parent_branch_id=parent_branch_id,
        fork_node_id=fork_node_id,
    )
    db.add(branch)
    await db.flush()
    return branch


async def get_branch(db: AsyncSession, branch_id: int) -> StoryBranch | None:
    return await db.get(StoryBranch, branch_id)


async def get_main_branch(db: AsyncSession, session_id: int) -> StoryBranch | None:
    return await db.scalar(
        select(StoryBranch)
        .where(StoryBranch.session_id == session_id, StoryBranch.is_main.is_(True))
        .order_by(StoryBranch.id)
        .limit(1)
    )


async def list_branches(db: AsyncSession, session_id: int) -> list[StoryBranch]:
    result = await db.scalars(
        select(StoryBranch)
        .where(StoryBranch.session_id == session_id)
        .order_by(StoryBranch.id)
    )
    return list(result)


async def max_round(db: AsyncSession, branch_id: int) -> int:
    value = await db.scalar(
        select(func.max(StoryNode.round)).where(StoryNode.branch_id == branch_id)
    )
    return int(value or 0)


async def nodes_by_round(
    db: AsyncSession, branch_id: int, round_no: int
) -> list[StoryNode]:
    result = await db.scalars(
        select(StoryNode)
        .where(StoryNode.branch_id == branch_id, StoryNode.round == round_no)
        .order_by(StoryNode.seq)
    )
    return list(result)


async def list_nodes(
    db: AsyncSession, branch_id: int, after_id: int = 0
) -> list[StoryNode]:
    result = await db.scalars(
        select(StoryNode)
        .where(StoryNode.branch_id == branch_id, StoryNode.id > after_id)
        .order_by(StoryNode.id)
    )
    return list(result)


async def add_node(db: AsyncSession, **fields: Any) -> StoryNode:
    node = StoryNode(**fields)
    db.add(node)
    await db.flush()
    return node


async def init_relations(
    db: AsyncSession, session_id: int, branch_id: int, character_ids: list[int]
) -> None:
    for from_id in character_ids:
        for to_id in character_ids:
            if from_id == to_id:
                continue
            db.add(
                CharacterRelation(
                    session_id=session_id,
                    branch_id=branch_id,
                    from_char_id=from_id,
                    to_char_id=to_id,
                )
            )
    await db.flush()


async def list_relations(db: AsyncSession, branch_id: int) -> list[CharacterRelation]:
    result = await db.scalars(
        select(CharacterRelation)
        .where(CharacterRelation.branch_id == branch_id)
        .order_by(CharacterRelation.id)
    )
    return list(result)


async def session_stats(
    db: AsyncSession, session_id: int, branch_id: int | None = None
) -> dict[str, Any]:
    node_filter = [StoryNode.session_id == session_id]
    if branch_id is not None:
        node_filter.append(StoryNode.branch_id == branch_id)

    total_nodes = await db.scalar(select(func.count()).select_from(StoryNode).where(*node_filter))
    max_round = await db.scalar(select(func.max(StoryNode.round)).where(*node_filter))
    by_speaker = (
        await db.execute(
            select(StoryNode.speaker_id, func.count())
            .where(*node_filter, StoryNode.speaker_type == "character")
            .group_by(StoryNode.speaker_id)
        )
    ).all()
    tokens = (
        await db.execute(
            select(
                func.coalesce(func.sum(LLMCallLog.prompt_tokens), 0),
                func.coalesce(func.sum(LLMCallLog.completion_tokens), 0),
            ).where(LLMCallLog.session_id == session_id)
        )
    ).one()
    return {
        "rounds": int(max_round or 0),
        "nodes": int(total_nodes or 0),
        "by_speaker": {str(speaker_id): count for speaker_id, count in by_speaker},
        "prompt_tokens": int(tokens[0] or 0),
        "completion_tokens": int(tokens[1] or 0),
    }

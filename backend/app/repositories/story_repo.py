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
    scene: str = "",
    parent_branch_id: int | None = None,
    fork_node_id: int | None = None,
) -> StoryBranch:
    branch = StoryBranch(
        session_id=session_id,
        name=name,
        scene=scene,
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


async def list_all_nodes(db: AsyncSession, session_id: int, limit: int = 2000) -> list[StoryNode]:
    result = await db.scalars(
        select(StoryNode)
        .where(StoryNode.session_id == session_id)
        .order_by(StoryNode.id)
        .limit(limit)
    )
    return list(result)


async def branch_node_counts(db: AsyncSession, session_id: int) -> dict[int, int]:
    rows = (
        await db.execute(
            select(StoryNode.branch_id, func.count())
            .where(StoryNode.session_id == session_id)
            .group_by(StoryNode.branch_id)
        )
    ).all()
    return {int(branch_id): int(count) for branch_id, count in rows}


async def add_node(db: AsyncSession, **fields: Any) -> StoryNode:
    node = StoryNode(**fields)
    db.add(node)
    await db.flush()
    return node


async def get_node(db: AsyncSession, node_id: int) -> StoryNode | None:
    return await db.get(StoryNode, node_id)


async def last_node(db: AsyncSession, branch_id: int) -> StoryNode | None:
    node = await db.scalar(
        select(StoryNode)
        .where(StoryNode.branch_id == branch_id)
        .order_by(StoryNode.round.desc(), StoryNode.seq.desc())
        .limit(1)
    )
    return node


async def max_seq(db: AsyncSession, branch_id: int, round_no: int) -> int:
    value = await db.scalar(
        select(func.max(StoryNode.seq)).where(
            StoryNode.branch_id == branch_id, StoryNode.round == round_no
        )
    )
    return int(value or 0)


async def latest_intervention(
    db: AsyncSession, branch_id: int, round_no: int | None = None, mode: str | None = None
) -> StoryNode | None:
    filters = [StoryNode.branch_id == branch_id, StoryNode.node_type == "intervention"]
    if round_no is not None:
        filters.append(StoryNode.round == round_no)
    nodes = (
        await db.scalars(
            select(StoryNode).where(*filters).order_by(StoryNode.id.desc()).limit(20)
        )
    ).all()
    for node in nodes:
        if mode is None or (node.payload or {}).get("mode") == mode:
            return node
    return None


async def clone_branch_nodes(
    db: AsyncSession,
    source_branch_id: int,
    target_branch_id: int,
    session_id: int,
    upto_node: StoryNode | None = None,
) -> int:
    """把源分支截至指定节点的历史复制到新分支，返回复制条数。"""
    filters = [StoryNode.branch_id == source_branch_id]
    nodes = (
        await db.scalars(select(StoryNode).where(*filters).order_by(StoryNode.id))
    ).all()
    if upto_node is not None:
        nodes = [
            node
            for node in nodes
            if (node.round, node.seq) <= (upto_node.round, upto_node.seq)
        ]

    id_map: dict[int, int] = {}
    for node in nodes:
        copied = StoryNode(
            session_id=session_id,
            branch_id=target_branch_id,
            parent_node_id=id_map.get(node.parent_node_id) if node.parent_node_id else None,
            round=node.round,
            seq=node.seq,
            node_type=node.node_type,
            speaker_type=node.speaker_type,
            speaker_id=node.speaker_id,
            content=node.content,
            payload=node.payload or {},
            visibility=node.visibility,
        )
        db.add(copied)
        await db.flush()
        id_map[node.id] = copied.id
    return len(nodes)


async def clone_relations(
    db: AsyncSession, source_branch_id: int, target_branch_id: int, session_id: int
) -> int:
    relations = (
        await db.scalars(
            select(CharacterRelation).where(CharacterRelation.branch_id == source_branch_id)
        )
    ).all()
    for relation in relations:
        db.add(
            CharacterRelation(
                session_id=session_id,
                branch_id=target_branch_id,
                from_char_id=relation.from_char_id,
                to_char_id=relation.to_char_id,
                affinity=relation.affinity,
                trust=relation.trust,
                fear=relation.fear,
                updated_round=relation.updated_round,
            )
        )
    await db.flush()
    return len(relations)


async def update_branch(
    db: AsyncSession,
    branch: StoryBranch,
    name: str | None = None,
    is_main: bool | None = None,
) -> StoryBranch:
    if name is not None:
        branch.name = name
    if is_main is not None:
        branch.is_main = is_main
    await db.flush()
    return branch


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
    branch_count = await db.scalar(
        select(func.count())
        .select_from(StoryBranch)
        .where(StoryBranch.session_id == session_id)
    )
    event_rows = (
        await db.scalars(
            select(StoryNode.content)
            .where(*node_filter, StoryNode.node_type == "event")
            .order_by(StoryNode.id.desc())
            .limit(20)
        )
    ).all()
    return {
        "rounds": int(max_round or 0),
        "nodes": int(total_nodes or 0),
        "branches": int(branch_count or 0),
        "by_speaker": {str(speaker_id): count for speaker_id, count in by_speaker},
        "events": list(event_rows),
        "prompt_tokens": int(tokens[0] or 0),
        "completion_tokens": int(tokens[1] or 0),
    }

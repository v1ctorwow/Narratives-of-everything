"""用户干预与分支派生业务层（M3）。

- 上帝模式：解析为导演指令，落一条 public intervention 节点，下一轮生效；
- 指令模式：作为目标角色的私有上下文注入，不强制服从；
- 两种模式都会从当前节点派生新分支，原分支保持不变。
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import get_llm
from app.core.errors import ApiError
from app.db.models import Character, StoryBranch, User
from app.repositories import story_repo
from app.schemas import BranchUpdate, ForkIn, InterveneIn
from app.services import story_service


async def _session_and_branch(db: AsyncSession, user: User, session_id: int, branch_id: int):
    session = await story_service._get_session(db, user, session_id, "editor")
    branch = await story_service._get_branch(db, session, branch_id)
    return session, branch


async def _new_branch_from(
    db: AsyncSession,
    session_id: int,
    parent_branch: StoryBranch,
    name: str,
    upto_node=None,
) -> StoryBranch:
    branch = await story_repo.create_branch(
        db,
        session_id,
        name,
        False,
        scene=parent_branch.scene or "",
        parent_branch_id=parent_branch.id,
        fork_node_id=upto_node.id if upto_node is not None else None,
    )
    await story_repo.clone_branch_nodes(
        db, parent_branch.id, branch.id, session_id, upto_node=upto_node
    )
    await story_repo.clone_relations(db, parent_branch.id, branch.id, session_id)
    return branch


async def intervene(
    db: AsyncSession, user: User, session_id: int, payload: InterveneIn
) -> dict[str, Any]:
    session, branch = await _session_and_branch(db, user, session_id, payload.branch_id)
    if session.status == "finished":
        raise ApiError(30001, "会话已结束，无法干预")

    current_round = await story_repo.max_round(db, branch.id)
    if current_round <= 0:
        raise ApiError(30001, "请先开始推演，再进行干预")

    directive: dict[str, Any] | None = None
    node_payload: dict[str, Any] = {"mode": payload.mode, "text": payload.text, "target_char_id": None}
    visibility = "public"

    if payload.mode == "command":
        if payload.target_char_id is None:
            raise ApiError(20002, "指令模式必须指定目标角色")
        target = await db.get(Character, payload.target_char_id)
        if target is None or target.project_id != session.project_id:
            raise ApiError(20002, "目标角色不属于当前项目")
        node_payload["target_char_id"] = target.id
        visibility = "private"
    else:
        scene = branch.scene or str((session.settings or {}).get("scene", ""))
        directive = await get_llm().parse_intervention(payload.text, scene)
        node_payload["directive"] = directive

    new_branch = await _new_branch_from(
        db,
        session_id,
        branch,
        f"支线 · 第 {current_round} 轮干预",
    )
    last_copy = await story_repo.last_node(db, new_branch.id)
    seq = await story_repo.max_seq(db, new_branch.id, current_round) + 1
    node = await story_repo.add_node(
        db,
        session_id=session_id,
        branch_id=new_branch.id,
        parent_node_id=last_copy.id if last_copy else None,
        round=current_round,
        seq=seq,
        node_type="intervention",
        speaker_type="user",
        speaker_id=None,
        content=payload.text,
        payload=node_payload,
        visibility=visibility,
    )
    await db.commit()
    await db.refresh(new_branch)
    return {
        "new_branch_id": new_branch.id,
        "node_id": node.id,
        "directive": directive,
        "branch": story_service.serialize_branch(new_branch),
    }


async def fork_at_node(
    db: AsyncSession, user: User, session_id: int, branch_id: int, payload: ForkIn
) -> dict[str, Any]:
    session, branch = await _session_and_branch(db, user, session_id, branch_id)
    node = await story_repo.get_node(db, payload.node_id)
    if node is None or node.branch_id != branch.id:
        raise ApiError(20001, "节点不属于当前分支")

    name = payload.name or f"回溯 · 第 {node.round} 轮"
    new_branch = await _new_branch_from(db, session_id, branch, name, upto_node=node)
    await db.commit()
    await db.refresh(new_branch)
    return {
        "new_branch_id": new_branch.id,
        "fork_node_id": node.id,
        "branch": story_service.serialize_branch(new_branch),
    }


async def update_branch(
    db: AsyncSession, user: User, session_id: int, branch_id: int, payload: BranchUpdate
) -> dict[str, Any]:
    session, branch = await _session_and_branch(db, user, session_id, branch_id)
    if payload.name is not None:
        branch.name = payload.name
    if payload.is_main is not None:
        if payload.is_main:
            for item in await story_repo.list_branches(db, session.id):
                item.is_main = item.id == branch.id
        elif branch.is_main:
            raise ApiError(30001, "必须保留一条主干分支")
    await db.commit()
    await db.refresh(branch)
    return story_service.serialize_branch(branch)

"""单轮编排图：导演计划 → 检索 → 角色行动 → 校验 → 修正 → 提交 → 旁白。

设计约束（对应开发文档 3.1）：
- 工具只产提案，统一在 commit 节点落库；
- commit 以 (branch_id, round, seq) 唯一键保证幂等；
- 单轮中间产物只存在于本图状态，结束即丢弃。
"""

from __future__ import annotations

import logging
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.ai.llm import get_llm, llm_model_name
from app.core import metrics
from app.db.base import async_session_factory
from app.db.models import (
    Character,
    CharacterRelation,
    CharacterVersion,
    CharMemory,
    LLMCallLog,
    StoryBranch,
    StoryNode,
    StorySession,
)
from app.repositories import story_repo
from app.services import retrieval_service
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)

MAX_CONTENT_LEN = 500
MAX_REVISIONS = 2


class RoundState(TypedDict, total=False):
    session_id: int
    branch_id: int
    project_id: int
    round: int
    scene: str
    max_rounds: int
    settings: dict[str, Any]
    characters: list[dict[str, Any]]
    recent_lines: list[str]
    retrieval: dict[int, dict[str, Any]]
    plan: dict[str, Any]
    proposals: list[dict[str, Any]]
    accepted: list[dict[str, Any]]
    rejected: list[dict[str, Any]]
    attempts: int
    committed: list[dict[str, Any]]
    narration: str
    should_end: bool
    error: str | None


async def _write_llm_log(
    state: RoundState, purpose: str, latency_ms: int, status: str
) -> None:
    try:
        async with async_session_factory() as db:
            db.add(
                LLMCallLog(
                    session_id=state.get("session_id", 0),
                    branch_id=state.get("branch_id", 0),
                    round=state.get("round", 0),
                    purpose=purpose,
                    model=llm_model_name(),
                    latency_ms=latency_ms,
                    status=status,
                )
            )
            await db.commit()
    except Exception:  # 日志失败不影响主流程
        logger.warning("写入 LLM 调用日志失败", exc_info=True)


async def _timed_llm(state: RoundState, purpose: str, coro):
    started = time.perf_counter()
    try:
        result = await coro
        elapsed = int((time.perf_counter() - started) * 1000)
        metrics.record_llm_call(purpose, "ok", elapsed)
        await _write_llm_log(state, purpose, elapsed, "ok")
        return result
    except Exception:
        elapsed = int((time.perf_counter() - started) * 1000)
        metrics.record_llm_call(purpose, "error", elapsed)
        await _write_llm_log(state, purpose, elapsed, "error")
        raise


async def _load_characters(db, project_id: int) -> list[dict[str, Any]]:
    rows = (
        await db.execute(
            select(Character, CharacterVersion)
            .join(
                CharacterVersion,
                Character.current_version_id == CharacterVersion.id,
                isouter=True,
            )
            .where(Character.project_id == project_id, Character.is_active.is_(True))
            .order_by(Character.id)
        )
    ).all()
    return [
        {
            "id": char.id,
            "name": char.name,
            "personality": version.personality if version else "",
            "background": version.background if version else "",
            "goal": version.goal if version else "",
            "speech_style": version.speech_style if version else "",
            "faction": version.faction if version else "",
        }
        for char, version in rows
    ]


async def _recent_lines(db, branch_id: int, limit: int = 12) -> list[str]:
    nodes = (
        await db.scalars(
            select(StoryNode)
            .where(StoryNode.branch_id == branch_id, StoryNode.visibility == "public")
            .order_by(StoryNode.id.desc())
            .limit(limit)
        )
    ).all()
    result: list[str] = []
    for node in reversed(nodes):
        if node.node_type in {"dialogue", "action", "narration", "event", "intervention"}:
            prefix = "旁白" if node.speaker_type == "narrator" else f"角色{node.speaker_id}"
            result.append(f"{prefix}：{node.content}")
    return result


async def plan_node(state: RoundState) -> dict[str, Any]:
    async with async_session_factory() as db:
        chars = await _load_characters(db, state["project_id"])
        session = await db.get(StorySession, state["session_id"])
        branch = await db.get(StoryBranch, state["branch_id"])
        initial_scene = (session.settings or {}).get("scene", "未知之地") if session else "未知之地"
        scene = (branch.scene or initial_scene) if branch else initial_scene
        recent = await _recent_lines(db, state["branch_id"])
        intervention = await story_repo.latest_intervention(
            db, state["branch_id"], max(state["round"] - 1, 0), mode="god"
        )

    directive: dict[str, Any] = {}
    if intervention is not None:
        directive = (intervention.payload or {}).get("directive") or {}

    max_chars = int(state.get("settings", {}).get("max_chars_per_round", 3))
    ctx = {
        "scene": scene,
        "characters": chars,
        "recent_lines": recent,
        "round": state["round"],
        "max_rounds": state.get("max_rounds", 50),
        "max_chars": max_chars,
        "forced_scene": directive.get("scene"),
        "intervention_instruction": directive.get("instruction"),
    }
    try:
        raw_plan = await _timed_llm(state, "plan", get_llm().plan(ctx))
    except Exception as exc:  # 模型失败走降级，不阻断本轮
        logger.warning("导演计划失败，降级: %s", exc)
        raw_plan = {"turn_order": [c["id"] for c in chars[:max_chars]], "goal": "继续推进"}

    valid_ids = {c["id"] for c in chars}
    turn_order = [cid for cid in raw_plan.get("turn_order", []) if cid in valid_ids][:max_chars]
    if not turn_order and chars:
        turn_order = [c["id"] for c in chars[:max_chars]]
    plan = {
        "turn_order": turn_order,
        "scene": raw_plan.get("scene") or directive.get("scene") or scene,
        "goal": raw_plan.get("goal") or "继续推进剧情",
        "should_end": bool(raw_plan.get("should_end")) or not chars,
    }

    if branch is not None and plan["scene"] != (branch.scene or ""):
        async with async_session_factory() as db2:
            stored = await db2.get(StoryBranch, state["branch_id"])
            if stored is not None:
                stored.scene = plan["scene"]
                await db2.commit()

    await ws_manager.publish(
        state["session_id"],
        state["branch_id"],
        "round_start",
        {"round": state["round"], "goal": plan["goal"], "turn_order": turn_order},
    )
    return {
        "characters": chars,
        "scene": plan["scene"],
        "plan": plan,
        "proposals": [],
        "accepted": [],
        "rejected": [],
        "attempts": 0,
        "should_end": plan["should_end"],
    }


async def retrieve_node(state: RoundState) -> dict[str, Any]:
    """并行获取每个登场角色的世界观、记忆与相关剧情（M2）。"""
    chars = {c["id"]: c for c in state.get("characters", [])}
    contexts: dict[int, dict[str, Any]] = {}
    async with async_session_factory() as db:
        for char_id in state.get("plan", {}).get("turn_order", []):
            character = chars.get(char_id)
            if character is None:
                continue
            try:
                contexts[char_id] = await retrieval_service.build_character_context(
                    db,
                    project_id=state["project_id"],
                    session_id=state["session_id"],
                    branch_id=state["branch_id"],
                    round_no=state["round"],
                    scene=state.get("scene", ""),
                    plan_goal=state.get("plan", {}).get("goal", ""),
                    character=character,
                )
            except Exception as exc:  # 单角色检索失败不影响整轮
                logger.warning("检索失败，跳过该角色上下文: %s", exc)
                contexts[char_id] = {
                    "world": [],
                    "memory": [],
                    "history": [],
                    "top_score": 0,
                    "latency_ms": 0,
                }
        await db.commit()
    if contexts:
        total_latency = sum(item.get("latency_ms", 0) for item in contexts.values())
        metrics.RETRIEVAL_LATENCY.observe(total_latency / 1000 / len(contexts))
    return {"retrieval": contexts}


def _visible_characters_text(characters: list[dict[str, Any]]) -> str:
    return "、".join(f"{c['id']}:{c['name']}" for c in characters)


def _retrieval_fields(state: RoundState, character_id: int) -> dict[str, Any]:
    context = state.get("retrieval", {}).get(character_id, {})
    return {
        "world_context": "\n".join(context.get("world", [])[:3]),
        "memory_context": "\n".join(context.get("memory", [])[:6]),
        "history_context": "\n".join(context.get("history", [])[:3]),
    }


async def _generate(state: RoundState, character: dict[str, Any]) -> dict[str, Any]:
    ctx = {
        "scene": state.get("scene", ""),
        "round": state.get("round", 1),
        "characters": state.get("characters", []),
        "recent_lines": state.get("recent_lines", []),
        "plan_goal": state.get("plan", {}).get("goal", ""),
        "visible_characters_text": _visible_characters_text(state.get("characters", [])),
        **_retrieval_fields(state, character["id"]),
    }
    try:
        raw = await _timed_llm(state, "act", get_llm().act(ctx, character))
        status = "ok"
    except Exception as exc:
        logger.warning("角色行动生成失败，降级为沉默: %s", exc)
        raw = {"act_type": "action", "content": f"{character['name']}沉默不语。", "visibility": "public"}
        status = "degraded"
    raw.update(
        {
            "char_id": character["id"],
            "char_name": character["name"],
            "status": status,
        }
    )
    return raw


async def act_node(state: RoundState) -> dict[str, Any]:
    chars = {c["id"]: c for c in state.get("characters", [])}
    proposals = []
    for cid in state.get("plan", {}).get("turn_order", []):
        char = chars.get(cid)
        if char is None:
            continue
        proposals.append(await _generate(state, char))
    return {"proposals": proposals}


async def validate_node(state: RoundState) -> dict[str, Any]:
    chars = {c["id"]: c for c in state.get("characters", [])}
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    for proposal in state.get("proposals", []):
        reason = _validate_proposal(proposal, chars)
        if reason:
            rejected.append({"proposal": proposal, "reason": reason})
        else:
            accepted.append(proposal)
    return {"accepted": accepted, "rejected": rejected}


def _validate_proposal(proposal: dict[str, Any], chars: dict[int, dict[str, Any]]) -> str | None:
    if proposal.get("char_id") not in chars:
        return "角色不在场"
    content = (proposal.get("content") or "").strip()
    if not content:
        return "内容为空"
    if len(content) > MAX_CONTENT_LEN:
        return "内容超长"
    if proposal.get("act_type") not in {"dialogue", "action", "inner"}:
        return "行为类型非法"
    if proposal.get("visibility") not in {"public", "private", "inner"}:
        return "可见性非法"
    target = proposal.get("target_char_id")
    if target is not None and target not in chars:
        return "对话目标不在场"
    return None


async def revise_node(state: RoundState) -> dict[str, Any]:
    chars = {c["id"]: c for c in state.get("characters", [])}
    proposals = list(state.get("proposals", []))
    rejected_ids = {item["proposal"].get("char_id") for item in state.get("rejected", [])}
    for index, proposal in enumerate(proposals):
        if proposal.get("char_id") not in rejected_ids:
            continue
        reason = next(
            (
                item["reason"]
                for item in state.get("rejected", [])
                if item["proposal"].get("char_id") == proposal.get("char_id")
            ),
            "",
        )
        char = chars.get(proposal["char_id"])
        if char is None:
            continue
        ctx = {
            "scene": state.get("scene", ""),
            "round": state.get("round", 1),
            "characters": state.get("characters", []),
            "recent_lines": state.get("recent_lines", []),
            "plan_goal": state.get("plan", {}).get("goal", ""),
            "visible_characters_text": _visible_characters_text(state.get("characters", [])),
            "reject_reason": reason,
            **_retrieval_fields(state, char["id"]),
        }
        try:
            raw = await _timed_llm(state, "act", get_llm().act(ctx, char))
        except Exception:
            raw = {"act_type": "action", "content": f"{char['name']}没有回应。", "visibility": "public"}
        raw.update({"char_id": char["id"], "char_name": char["name"], "status": "revised"})
        proposals[index] = raw
    return {"proposals": proposals, "attempts": state.get("attempts", 0) + 1}


def route_after_validate(state: RoundState) -> str:
    if state.get("rejected") and state.get("attempts", 0) < MAX_REVISIONS:
        return "revise"
    return "commit"


def _serialize_node(node: StoryNode, characters: list[dict[str, Any]]) -> dict[str, Any]:
    names = {c["id"]: c["name"] for c in characters}
    return {
        "node_id": node.id,
        "round": node.round,
        "seq": node.seq,
        "node_type": node.node_type,
        "speaker_type": node.speaker_type,
        "speaker_id": node.speaker_id,
        "speaker_name": names.get(node.speaker_id) if node.speaker_id else None,
        "content": node.content,
        "visibility": node.visibility,
    }


async def _apply_relation(db, state: RoundState, proposal: dict[str, Any]) -> None:
    target = proposal.get("target_char_id")
    if target is None or proposal.get("act_type") != "dialogue":
        return
    deltas = [(proposal["char_id"], target, {"affinity": 2, "trust": 1}), (target, proposal["char_id"], {"trust": 1})]
    for from_id, to_id, delta in deltas:
        relation = await db.scalar(
            select(CharacterRelation).where(
                CharacterRelation.branch_id == state["branch_id"],
                CharacterRelation.from_char_id == from_id,
                CharacterRelation.to_char_id == to_id,
            )
        )
        if relation is None:
            relation = CharacterRelation(
                session_id=state["session_id"],
                branch_id=state["branch_id"],
                from_char_id=from_id,
                to_char_id=to_id,
            )
            db.add(relation)
        relation.affinity = max(0, min(100, relation.affinity + delta.get("affinity", 0)))
        relation.trust = max(0, min(100, relation.trust + delta.get("trust", 0)))
        relation.fear = max(0, min(100, relation.fear + delta.get("fear", 0)))
        relation.updated_round = state["round"]


async def commit_node(state: RoundState) -> dict[str, Any]:
    session_id = state["session_id"]
    branch_id = state["branch_id"]
    round_no = state["round"]
    characters = state.get("characters", [])

    async with async_session_factory() as db:
        existing = (
            await db.scalars(
                select(StoryNode)
                .where(StoryNode.branch_id == branch_id, StoryNode.round == round_no)
                .order_by(StoryNode.seq)
            )
        ).all()
        if existing:
            # 幂等命中：该轮已提交
            return {"committed": [_serialize_node(n, characters) for n in existing]}

        seq = 1
        parent_id: int | None = None
        committed: list[dict[str, Any]] = []
        accepted = state.get("accepted", [])

        if not accepted:
            node = StoryNode(
                session_id=session_id,
                branch_id=branch_id,
                round=round_no,
                seq=seq,
                node_type="system",
                speaker_type="system",
                content="本轮无人可行动，剧情暂时停滞。",
                payload={"reason": "no_action"},
                visibility="public",
            )
            db.add(node)
            await db.flush()
            committed.append(_serialize_node(node, characters))
        else:
            for proposal in accepted:
                act_type = proposal.get("act_type", "action")
                node = StoryNode(
                    session_id=session_id,
                    branch_id=branch_id,
                    parent_node_id=parent_id,
                    round=round_no,
                    seq=seq,
                    node_type="dialogue" if act_type == "dialogue" else "action",
                    speaker_type="character",
                    speaker_id=proposal["char_id"],
                    content=proposal["content"].strip()[:MAX_CONTENT_LEN],
                    payload={
                        "act_type": act_type,
                        "target_char_id": proposal.get("target_char_id"),
                        "status": proposal.get("status", "ok"),
                    },
                    visibility=proposal.get("visibility", "public"),
                )
                db.add(node)
                await db.flush()
                parent_id = node.id
                committed.append(_serialize_node(node, characters))
                await _apply_relation(db, state, proposal)

                db.add(
                    CharMemory(
                        character_id=proposal["char_id"],
                        branch_id=branch_id,
                        source_node_id=node.id,
                        memory_type="short",
                        content=proposal["content"].strip()[:MAX_CONTENT_LEN],
                        importance=3,
                        round=round_no,
                    )
                )
                seq += 1

        try:
            await db.commit()
        except IntegrityError:
            # 并发重复提交，视为已提交
            await db.rollback()
            existing = (
                await db.scalars(
                    select(StoryNode)
                    .where(StoryNode.branch_id == branch_id, StoryNode.round == round_no)
                    .order_by(StoryNode.seq)
                )
            ).all()
            return {"committed": [_serialize_node(n, characters) for n in existing]}

    for item in committed:
        await ws_manager.publish(session_id, branch_id, "line", item)
    return {"committed": committed}


async def narrate_node(state: RoundState) -> dict[str, Any]:
    session_id = state["session_id"]
    branch_id = state["branch_id"]
    round_no = state["round"]
    characters = state.get("characters", [])

    ctx = {"scene": state.get("scene", ""), "round": round_no}
    lines = [
        {"speaker": item.get("speaker_name") or "旁白", "content": item["content"]}
        for item in state.get("committed", [])
        if item["node_type"] != "system"
    ]
    try:
        narration = await _timed_llm(state, "narrate", get_llm().narrate(ctx, lines))
    except Exception:
        narration = "场面暂时恢复了平静。"

    async with async_session_factory() as db:
        last_seq = await db.scalar(
            select(StoryNode.seq)
            .where(StoryNode.branch_id == branch_id, StoryNode.round == round_no)
            .order_by(StoryNode.seq.desc())
            .limit(1)
        )
        node = StoryNode(
            session_id=session_id,
            branch_id=branch_id,
            round=round_no,
            seq=(last_seq or 0) + 1,
            node_type="narration",
            speaker_type="narrator",
            content=narration[:MAX_CONTENT_LEN * 2],
            payload={},
            visibility="public",
        )
        db.add(node)
        if state.get("should_end"):
            session = await db.get(StorySession, session_id)
            if session is not None:
                session.status = "finished"
        await db.commit()
        await db.refresh(node)
        serialized = _serialize_node(node, characters)

    await ws_manager.publish(session_id, branch_id, "line", serialized)
    return {"narration": narration}


def build_round_graph():
    builder = StateGraph(RoundState)
    builder.add_node("plan", plan_node)
    builder.add_node("retrieve", retrieve_node)
    builder.add_node("act", act_node)
    builder.add_node("validate", validate_node)
    builder.add_node("revise", revise_node)
    builder.add_node("commit", commit_node)
    builder.add_node("narrate", narrate_node)

    builder.add_edge(START, "plan")
    builder.add_edge("plan", "retrieve")
    builder.add_edge("retrieve", "act")
    builder.add_edge("act", "validate")
    builder.add_conditional_edges(
        "validate", route_after_validate, {"revise": "revise", "commit": "commit"}
    )
    builder.add_edge("revise", "validate")
    builder.add_edge("commit", "narrate")
    builder.add_edge("narrate", END)
    return builder.compile()


round_graph = build_round_graph()

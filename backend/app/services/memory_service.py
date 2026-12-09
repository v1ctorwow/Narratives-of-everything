"""短期记忆与剧情上下文检索。

M2 先用 MySQL 中最近剧情承载短期记忆；接 Redis List 时替换本模块的读取实现即可。
"""

from __future__ import annotations

import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import Character, CharMemory, StoryNode

_TOKEN = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")


def _tokens(text: str) -> set[str]:
    raw = _TOKEN.findall(text.lower())
    features = set(raw)
    cjk = [token for token in raw if len(token) == 1 and "\u4e00" <= token <= "\u9fff"]
    for first, second in zip(cjk, cjk[1:], strict=False):
        features.add(first + second)
    return features


async def _name_map(db: AsyncSession, speaker_ids: set[int]) -> dict[int, str]:
    if not speaker_ids:
        return {}
    rows = await db.scalars(select(Character).where(Character.id.in_(speaker_ids)))
    return {item.id: item.name for item in rows}


def _visible(node: StoryNode, character_id: int) -> bool:
    if node.visibility == "public":
        return True
    if node.visibility == "private":
        target = (node.payload or {}).get("target_char_id")
        return node.speaker_id == character_id or target == character_id
    return node.speaker_id == character_id


async def short_term(
    db: AsyncSession, branch_id: int, character_id: int, limit: int = 8
) -> list[str]:
    nodes = (
        await db.scalars(
            select(StoryNode)
            .where(
                StoryNode.branch_id == branch_id,
                StoryNode.node_type.in_(["dialogue", "action", "event", "intervention"]),
            )
            .order_by(StoryNode.id.desc())
            .limit(limit * 6)
        )
    ).all()
    names = await _name_map(db, {node.speaker_id for node in nodes if node.speaker_id})
    lines: list[str] = []
    for node in reversed(nodes):
        if not _visible(node, character_id):
            continue
        speaker = names.get(node.speaker_id or 0, "旁白" if node.speaker_type == "narrator" else "某人")
        lines.append(f"{speaker}：{node.content}")
        if len(lines) >= limit:
            break
    return lines


async def long_term(
    db: AsyncSession, character_id: int, branch_id: int, limit: int = 5
) -> list[str]:
    rows = (
        await db.scalars(
            select(CharMemory)
            .where(CharMemory.character_id == character_id, CharMemory.branch_id == branch_id)
            .order_by(CharMemory.id.desc())
            .limit(limit)
        )
    ).all()
    return [row.content for row in rows]


async def related_history(
    db: AsyncSession, branch_id: int, query: str, limit: int = 3
) -> list[str]:
    query_tokens = _tokens(query)
    if not query_tokens:
        return []
    nodes = (
        await db.scalars(
            select(StoryNode)
            .where(StoryNode.branch_id == branch_id, StoryNode.visibility == "public")
            .order_by(StoryNode.id.desc())
            .limit(200)
        )
    ).all()
    names = await _name_map(db, {node.speaker_id for node in nodes if node.speaker_id})
    scored: list[tuple[float, StoryNode]] = []
    for node in nodes:
        if node.node_type not in {"dialogue", "action", "event", "intervention"}:
            continue
        overlap = len(query_tokens & _tokens(node.content))
        if overlap > 0:
            scored.append((overlap / (len(query_tokens) + 1), node))
    scored.sort(key=lambda item: item[0], reverse=True)
    result: list[str] = []
    for _, node in scored[:limit]:
        speaker = names.get(node.speaker_id or 0, "旁白" if node.speaker_type == "narrator" else "某人")
        result.append(f"第{node.round}轮 {speaker}：{node.content}")
    return result


def short_term_round_window() -> int:
    return settings.short_term_rounds

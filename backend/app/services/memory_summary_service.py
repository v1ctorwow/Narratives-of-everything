"""长期记忆摘要：每 N 轮按分支生成角色摘要，失败下一轮自动重试。"""

from __future__ import annotations

import logging

from sqlalchemy import func, select

from app.ai.llm import get_llm
from app.core.config import settings
from app.db.base import async_session_factory
from app.db.models import Character, CharMemory, StoryNode, StorySession
from app.repositories import character_repo
from app.services import tasks

logger = logging.getLogger(__name__)


async def maybe_summarize(session_id: int, branch_id: int, round_no: int) -> None:
    if round_no <= 0:
        return
    async with async_session_factory() as db:
        last_round = await db.scalar(
            select(func.max(CharMemory.round)).where(
                CharMemory.branch_id == branch_id, CharMemory.memory_type == "summary"
            )
        )
    if round_no - int(last_round or 0) < settings.summary_interval:
        return
    await tasks.submit_task(
        f"summary:{branch_id}:{round_no}",
        lambda: _summarize(session_id, branch_id, round_no),
    )


async def _summarize(session_id: int, branch_id: int, round_no: int) -> None:
    async with async_session_factory() as db:
        session = await db.get(StorySession, session_id)
        if session is None:
            return
        char_ids = list((session.settings or {}).get("character_ids", []))
        nodes = (
            await db.scalars(
                select(StoryNode)
                .where(
                    StoryNode.branch_id == branch_id,
                    StoryNode.round > round_no - settings.summary_window,
                    StoryNode.round <= round_no,
                )
                .order_by(StoryNode.round, StoryNode.seq)
            )
        ).all()
        characters = [
            char
            for char in (
                await db.scalars(
                    select(Character).where(
                        Character.project_id == session.project_id,
                        Character.is_active.is_(True),
                    )
                )
            ).all()
            if not char_ids or char.id in char_ids
        ]
        names = {char.id: char.name for char in characters}
        persona = {}
        for char in characters:
            version = await character_repo.get_version(db, char.current_version_id)
            persona[char.id] = {
                "name": char.name,
                "personality": version.personality if version else "",
                "goal": version.goal if version else "",
            }
        existing = {
            row.character_id
            for row in (
                await db.scalars(
                    select(CharMemory).where(
                        CharMemory.branch_id == branch_id,
                        CharMemory.memory_type == "summary",
                        CharMemory.round == round_no,
                    )
                )
            ).all()
        }

    if not nodes:
        return

    for char in characters:
        if char.id in existing:
            continue
        lines: list[str] = []
        for node in nodes:
            if not memory_service_visible(node, char.id):
                continue
            speaker = names.get(node.speaker_id or 0, "旁白" if node.speaker_type == "narrator" else "某人")
            lines.append(f"第{node.round}轮 {speaker}：{node.content}")
        if not lines:
            continue
        try:
            content = await get_llm().summarize(persona.get(char.id, {"name": char.name}), lines)
        except Exception as exc:
            logger.warning("长期记忆摘要失败 character=%s: %s", char.id, exc)
            continue
        async with async_session_factory() as db:
            db.add(
                CharMemory(
                    character_id=char.id,
                    branch_id=branch_id,
                    memory_type="summary",
                    content=content[:1000],
                    importance=4,
                    round=round_no,
                    weight=4.0,
                )
            )
            await db.commit()


def memory_service_visible(node: StoryNode, character_id: int) -> bool:
    if node.visibility == "public":
        return True
    if node.visibility == "private":
        target = (node.payload or {}).get("target_char_id")
        return node.speaker_id == character_id or target == character_id
    return node.speaker_id == character_id

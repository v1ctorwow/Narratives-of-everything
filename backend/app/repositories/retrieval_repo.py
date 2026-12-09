"""检索命中日志数据访问层。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import RetrievalLog


async def create(
    db: AsyncSession,
    session_id: int | None,
    branch_id: int | None,
    round_no: int,
    character_id: int | None,
    query: str,
    hit_chunk_ids: list[int],
    top_score: float,
    latency_ms: int,
) -> RetrievalLog:
    log = RetrievalLog(
        session_id=session_id,
        branch_id=branch_id,
        round=round_no,
        character_id=character_id,
        query=query[:2000],
        hit_chunk_ids=hit_chunk_ids,
        top_score=top_score,
        latency_ms=latency_ms,
    )
    db.add(log)
    await db.flush()
    return log

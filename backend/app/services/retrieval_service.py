"""分层检索：世界观 top-k + 角色记忆 + 相关剧情，带命中日志。"""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.embeddings import get_embedder
from app.ai.vector_store import get_vector_store
from app.core.config import settings
from app.db.models import Project, WorldChunk
from app.repositories import chunk_repo, retrieval_repo
from app.services import memory_service

logger = logging.getLogger(__name__)


async def _rerank(query: str, candidates: list[tuple[WorldChunk, float]]) -> list[tuple[WorldChunk, float]]:
    if not settings.rerank_url or len(candidates) < 2:
        return candidates
    url = settings.rerank_url.rstrip("/")
    if not url.endswith("/rerank"):
        url += "/rerank"
    try:
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            response = await client.post(
                url,
                json={"query": query, "texts": [item.content for item, _ in candidates]},
            )
            response.raise_for_status()
            ranked = response.json()
        ordered = []
        for item in sorted(ranked, key=lambda row: row.get("score", 0), reverse=True):
            index = int(item["index"])
            if 0 <= index < len(candidates):
                ordered.append((candidates[index][0], float(item["score"])))
        return ordered or candidates
    except Exception as exc:  # 重排不可用不阻断检索
        logger.warning("Reranker 不可用，使用向量分数: %s", exc)
        return candidates


async def retrieve_world(
    db: AsyncSession, project_id: int, query: str, top_k: int | None = None
) -> list[tuple[WorldChunk, float]]:
    top_k = top_k or settings.rag_world_top_k
    project = await db.get(Project, project_id)
    if project is None or project.active_index_version <= 0:
        return []

    try:
        embeddings = await get_embedder().embed([query])
        query_vector = embeddings[0]
        hits = await get_vector_store().search(
            db, project_id, project.active_index_version, query_vector, max(top_k * 2, top_k)
        )
    except Exception as exc:  # 检索不可用时降级为无 RAG，不阻断推演
        logger.warning("检索不可用，降级为无 RAG: %s", exc)
        return []
    if not hits:
        return []

    chunks = {chunk.id: chunk for chunk in await chunk_repo.list_by_ids(db, [item[0] for item in hits])}
    candidates: list[tuple[WorldChunk, float]] = []
    for chunk_id, score in hits:
        chunk = chunks.get(chunk_id)
        if chunk is None or not chunk.enabled:
            continue
        hybrid = score * 0.85 + (chunk.importance / 5) * 0.15
        candidates.append((chunk, hybrid))
    candidates.sort(key=lambda item: item[1], reverse=True)
    return (await _rerank(query, candidates))[:top_k]


async def build_character_context(
    db: AsyncSession,
    project_id: int,
    session_id: int | None,
    branch_id: int,
    round_no: int,
    scene: str,
    plan_goal: str,
    character: dict[str, Any],
) -> dict[str, Any]:
    started = time.perf_counter()
    query = "；".join(
        part
        for part in [scene, plan_goal, character.get("goal", ""), character.get("personality", "")]
        if part
    )
    world = await retrieve_world(db, project_id, query)

    memory = await memory_service.short_term(db, branch_id, character["id"])
    memory.extend(
        await memory_service.long_term(db, character["id"], branch_id, round_no)
    )
    history = await memory_service.related_history(db, branch_id, query)

    top_score = world[0][1] if world else 0.0
    latency = int((time.perf_counter() - started) * 1000)
    if session_id is not None:
        await retrieval_repo.create(
            db,
            session_id=session_id,
            branch_id=branch_id,
            round_no=round_no,
            character_id=character["id"],
            query=query,
            hit_chunk_ids=[chunk.id for chunk, _ in world],
            top_score=top_score,
            latency_ms=latency,
        )
    return {
        "world": [chunk.content for chunk, _ in world],
        "world_ids": [chunk.id for chunk, _ in world],
        "memory": memory,
        "history": history,
        "top_score": top_score,
        "latency_ms": latency,
    }


async def debug_retrieve(
    db: AsyncSession, project_id: int, query: str, top_k: int = 5
) -> list[dict[str, Any]]:
    results = await retrieve_world(db, project_id, query, top_k)
    return [
        {
            "chunk_id": chunk.id,
            "material_id": chunk.material_id,
            "category": chunk.category,
            "content": chunk.content,
            "importance": chunk.importance,
            "score": round(score, 4),
        }
        for chunk, score in results
    ]

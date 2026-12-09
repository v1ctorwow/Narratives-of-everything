"""索引构建业务层：新版本构建完成后切换 project.active_index_version。"""

from __future__ import annotations

import logging

from app.ai.embeddings import get_embedder
from app.ai.vector_store import get_vector_store
from app.db.base import async_session_factory
from app.db.models import IndexJob
from app.repositories import chunk_repo, index_repo
from app.services import tasks

logger = logging.getLogger(__name__)

# 同一项目在索引期间又有新切片时，标记 dirty 后串行重跑
_dirty: set[int] = set()
BATCH_SIZE = 32


async def request_index(project_id: int) -> None:
    _dirty.add(project_id)
    await tasks.submit_task(f"index:project:{project_id}", lambda: _worker(project_id))


async def _worker(project_id: int) -> None:
    while project_id in _dirty:
        _dirty.discard(project_id)
        await build_index(project_id)


async def build_index(project_id: int) -> None:
    async with async_session_factory() as db:
        chunks = await chunk_repo.list_enabled_by_project(db, project_id)
        version = await index_repo.next_version(db, project_id)
        job = await index_repo.create_job(db, project_id, version, len(chunks))
        job_id = job.id
        await db.commit()

    if not chunks:
        async with async_session_factory() as db:
            job = await db.get(IndexJob, job_id)
            if job is not None:
                await index_repo.finish_job(db, job, "done")
            await index_repo.set_active_version(db, project_id, version)
            await db.commit()
        return

    embedder = get_embedder()
    vectors: list[tuple[int, list[float]]] = []
    try:
        for start in range(0, len(chunks), BATCH_SIZE):
            batch = chunks[start : start + BATCH_SIZE]
            embeddings = await embedder.embed([item.content for item in batch])
            vectors.extend(
                (item.id, vector)
                for item, vector in zip(batch, embeddings, strict=False)
            )

        async with async_session_factory() as db:
            await get_vector_store().upsert(db, project_id, version, vectors)
            await chunk_repo.mark_indexed(db, [item.id for item in chunks], version)
            await index_repo.set_active_version(db, project_id, version)
            job = await db.get(IndexJob, job_id)
            if job is not None:
                await index_repo.finish_job(db, job, "done")
            await db.commit()
        logger.info("索引完成 project=%s version=%s chunks=%s", project_id, version, len(chunks))
    except Exception as exc:
        logger.exception("索引失败 project=%s version=%s", project_id, version)
        async with async_session_factory() as db:
            job = await db.get(IndexJob, job_id)
            if job is not None:
                await index_repo.finish_job(db, job, "failed", str(exc))
            await db.commit()
        raise

"""索引任务数据访问层。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import IndexJob, Project


async def next_version(db: AsyncSession, project_id: int) -> int:
    value = await db.scalar(
        select(func.max(IndexJob.index_version)).where(IndexJob.project_id == project_id)
    )
    project = await db.get(Project, project_id)
    active = project.active_index_version if project else 0
    return max(int(value or 0), active) + 1


async def create_job(
    db: AsyncSession, project_id: int, version: int, total_chunks: int
) -> IndexJob:
    job = IndexJob(
        project_id=project_id,
        index_version=version,
        status="running",
        total_chunks=total_chunks,
        started_at=datetime.now(UTC).replace(tzinfo=None),
    )
    db.add(job)
    await db.flush()
    return job


async def finish_job(
    db: AsyncSession, job: IndexJob, status: str, error_msg: str | None = None
) -> None:
    job.status = status
    job.error_msg = error_msg[:512] if error_msg else None
    job.finished_at = datetime.now(UTC).replace(tzinfo=None)
    await db.flush()


async def list_jobs(db: AsyncSession, project_id: int, limit: int = 20) -> list[IndexJob]:
    result = await db.scalars(
        select(IndexJob)
        .where(IndexJob.project_id == project_id)
        .order_by(IndexJob.id.desc())
        .limit(limit)
    )
    return list(result)


async def set_active_version(db: AsyncSession, project_id: int, version: int) -> None:
    project = await db.get(Project, project_id)
    if project is not None:
        project.active_index_version = version
        await db.flush()

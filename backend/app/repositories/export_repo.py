"""导出任务数据访问层。"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import ExportTask


async def create(
    db: AsyncSession, session_id: int, branch_id: int, fmt: str
) -> ExportTask:
    task = ExportTask(
        session_id=session_id,
        branch_id=branch_id,
        format=fmt,
        status="pending",
    )
    db.add(task)
    await db.flush()
    return task


async def get(db: AsyncSession, task_id: int) -> ExportTask | None:
    return await db.get(ExportTask, task_id)


async def list_by_session(db: AsyncSession, session_id: int) -> list[ExportTask]:
    result = await db.scalars(
        select(ExportTask)
        .where(ExportTask.session_id == session_id)
        .order_by(ExportTask.id.desc())
    )
    return list(result)


async def finish(
    db: AsyncSession, task: ExportTask, status: str, file_url: str | None = None
) -> None:
    task.status = status
    task.file_url = file_url
    task.finished_at = datetime.now(UTC).replace(tzinfo=None)
    await db.flush()

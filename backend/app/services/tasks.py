"""异步任务受理。

M1 使用进程内 asyncio 任务（接口语义与 ARQ 一致：受理即返回 task_id）。
接 ARQ 时只需把 create_task 换成 enqueue_job；测试可用 RUN_TASKS_INLINE=true 同步执行。
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from app.core.config import settings

logger = logging.getLogger(__name__)

_tasks: dict[str, asyncio.Task] = {}
_locks: dict[str, asyncio.Lock] = {}


def _lock_for(key: str) -> asyncio.Lock:
    if key not in _locks:
        _locks[key] = asyncio.Lock()
    return _locks[key]


def is_running(key: str) -> bool:
    task = _tasks.get(key)
    return task is not None and not task.done()


def is_branch_running(branch_id: int) -> bool:
    """分支下任意一轮仍在执行。轮次键按 round 递增，单看当前键挡不住提前点击。"""
    prefix = f"round:{branch_id}:"
    return any(key.startswith(prefix) and not task.done() for key, task in _tasks.items())


async def run_task(key: str, factory: Callable[[], Awaitable[None]]) -> None:
    """同一幂等键串行执行，防止并发重复推进同一轮。"""
    async with _lock_for(key):
        try:
            await factory()
        except Exception:  # 任务失败不能拖垮 API 进程
            logger.exception("后台任务失败: %s", key)


async def submit_task(key: str, factory: Callable[[], Awaitable[None]]) -> str:
    if is_running(key):
        return key
    if settings.run_tasks_inline:
        await run_task(key, factory)
        return key
    _tasks[key] = asyncio.create_task(run_task(key, factory))
    return key


async def wait_task(key: str) -> None:
    """测试/冒烟用：等待指定任务完成。"""
    task = _tasks.get(key)
    if task is not None:
        await task

"""导出业务层：txt / md / script / json 四种格式，异步任务 + 下载。"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ApiError
from app.db.base import async_session_factory
from app.db.models import Character, ExportTask, StoryNode, StorySession, User
from app.repositories import export_repo, story_repo
from app.schemas import ExportIn
from app.services import story_service, tasks

logger = logging.getLogger(__name__)

FORMAT_META = {
    "txt": (".txt", "text/plain; charset=utf-8"),
    "md": (".md", "text/markdown; charset=utf-8"),
    "script": (".script.txt", "text/plain; charset=utf-8"),
    "json": (".json", "application/json; charset=utf-8"),
}


def serialize_export(task: ExportTask) -> dict[str, Any]:
    return {
        "id": task.id,
        "session_id": task.session_id,
        "branch_id": task.branch_id,
        "format": task.format,
        "status": task.status,
        "download_url": f"/api/v1/exports/{task.id}/download" if task.status == "done" else None,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
    }


def _speaker(node: StoryNode, names: dict[int, str]) -> str:
    if node.speaker_type == "narrator":
        return "旁白"
    if node.speaker_type == "system":
        return "系统"
    if node.speaker_type == "user":
        return "用户"
    return names.get(node.speaker_id or 0, "某人")


def _format_txt(
    session_name: str, branch_name: str, nodes: list[StoryNode], names: dict[int, str]
) -> str:
    lines = [f"《{session_name}》", f"分支：{branch_name}", ""]
    current_round = None
    for node in nodes:
        if node.round != current_round:
            current_round = node.round
            lines.extend(["", f"第 {current_round} 轮", ""])
        content = node.content.strip()
        if node.node_type == "intervention":
            lines.append(f"【干预】{content}")
        elif node.speaker_type == "narrator":
            lines.append(f"旁白：{content}")
        elif node.speaker_type == "system":
            lines.append(f"【系统】{content}")
        else:
            lines.append(f"{_speaker(node, names)}：{content}")
    return "\n".join(lines) + "\n"


def _format_md(
    session_name: str, branch_name: str, nodes: list[StoryNode], names: dict[int, str]
) -> str:
    lines = [f"# {session_name}", "", f"> 分支：{branch_name}", ""]
    current_round = None
    for node in nodes:
        if node.round != current_round:
            current_round = node.round
            lines.extend([f"## 第 {current_round} 轮", ""])
        content = node.content.strip()
        if node.node_type == "intervention":
            lines.extend([f"> **导演干预**：{content}", ""])
        elif node.speaker_type == "narrator":
            lines.extend([f"*旁白：{content}*", ""])
        elif node.speaker_type == "system":
            lines.extend([f"> {content}", ""])
        else:
            lines.extend([f"**{_speaker(node, names)}**：{content}", ""])
    return "\n".join(lines).strip() + "\n"


def _format_script(
    session_name: str, branch_name: str, scene: str, nodes: list[StoryNode], names: dict[int, str]
) -> str:
    lines = [f"# {session_name}", f"# 分支：{branch_name}", ""]
    current_round = None
    for node in nodes:
        if node.round != current_round:
            current_round = node.round
            lines.extend([f"【第 {current_round} 轮】", f"场景：{scene or '未设定'}", ""])
        content = node.content.strip()
        if node.node_type == "intervention":
            lines.append(f"（导演干预：{content}）")
        elif node.speaker_type == "narrator":
            lines.append(f"旁白：{content}")
        elif node.speaker_type == "system":
            lines.append(f"（{content}）")
        else:
            target = (node.payload or {}).get("target_char_id")
            alias = f"（对{names.get(target, '众人')}）" if target else ""
            lines.append(f"{_speaker(node, names)}{alias}：{content}")
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _format_json(
    session,
    branch,
    nodes: list[StoryNode],
    names: dict[int, str],
) -> str:
    payload = {
        "session": {
            "id": session.id,
            "name": session.name,
            "mode": session.mode,
            "max_rounds": session.max_rounds,
        },
        "branch": {
            "id": branch.id,
            "name": branch.name,
            "scene": branch.scene,
            "is_main": branch.is_main,
        },
        "exported_at": datetime.now(UTC).isoformat(),
        "nodes": [
            {
                "id": node.id,
                "round": node.round,
                "seq": node.seq,
                "node_type": node.node_type,
                "speaker_type": node.speaker_type,
                "speaker_id": node.speaker_id,
                "speaker_name": _speaker(node, names),
                "content": node.content,
                "visibility": node.visibility,
                "payload": node.payload or {},
            }
            for node in nodes
        ],
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


async def create_export(
    db: AsyncSession, user: User, session_id: int, payload: ExportIn
) -> dict[str, Any]:
    session = await story_service._get_session(db, user, session_id, "viewer")
    await story_service._get_branch(db, session, payload.branch_id)
    if (
        payload.start_round
        and payload.end_round
        and payload.start_round > payload.end_round
    ):
        raise ApiError(20002, "起始轮次不能大于结束轮次")
    if payload.format not in FORMAT_META:
        raise ApiError(20002, "不支持的导出格式")
    task = await export_repo.create(db, session_id, payload.branch_id, payload.format)
    task_id = task.id
    await db.commit()
    await db.refresh(task)

    await tasks.submit_task(
        f"export:{task_id}",
        lambda: _run_export(
            task_id, payload.start_round, payload.end_round
        ),
    )
    await db.refresh(task)
    return serialize_export(task)


async def _run_export(
    export_id: int, start_round: int | None, end_round: int | None
) -> None:
    async with async_session_factory() as db:
        task = await export_repo.get(db, export_id)
        if task is None:
            return
        task.status = "running"
        await db.commit()
        session = await db.get(StorySession, task.session_id)
        branch = await story_repo.get_branch(db, task.branch_id)
        if session is None or branch is None:
            await export_repo.finish(db, task, "failed")
            await db.commit()
            return
        nodes = await story_repo.list_nodes(db, branch.id)
        if start_round:
            nodes = [node for node in nodes if node.round >= start_round]
        if end_round:
            nodes = [node for node in nodes if node.round <= end_round]
        names = {
            char.id: char.name
            for char in (
                await db.scalars(select(Character).where(Character.project_id == session.project_id))
            ).all()
        }
        fmt = task.format

    try:
        if fmt == "txt":
            content = _format_txt(session.name, branch.name, nodes, names)
        elif fmt == "md":
            content = _format_md(session.name, branch.name, nodes, names)
        elif fmt == "script":
            content = _format_script(
                session.name, branch.name, branch.scene or "", nodes, names
            )
        else:
            content = _format_json(session, branch, nodes, names)

        suffix, _ = FORMAT_META[fmt]
        directory = Path(settings.export_dir).resolve()
        directory.mkdir(parents=True, exist_ok=True)
        safe_branch = re.sub(r"[^\w\u4e00-\u9fff-]+", "_", branch.name)[:30]
        path = directory / f"export_{export_id}_{safe_branch}{suffix}"
        path.write_text(content, encoding="utf-8")

        async with async_session_factory() as db:
            task = await export_repo.get(db, export_id)
            if task is not None:
                await export_repo.finish(db, task, "done", str(path))
            await db.commit()
    except Exception as exc:
        logger.exception("导出失败 export=%s", export_id)
        async with async_session_factory() as db:
            task = await export_repo.get(db, export_id)
            if task is not None:
                await export_repo.finish(db, task, "failed")
            await db.commit()
        raise exc


async def list_exports(db: AsyncSession, user: User, session_id: int) -> list[dict[str, Any]]:
    await story_service._get_session(db, user, session_id, "viewer")
    tasks_list = await export_repo.list_by_session(db, session_id)
    return [serialize_export(task) for task in tasks_list]


async def get_download(
    db: AsyncSession, user: User, export_id: int
) -> tuple[Path, str, str]:
    task = await export_repo.get(db, export_id)
    if task is None:
        raise ApiError(20001, "导出任务不存在")
    session = await story_service._get_session(db, user, task.session_id, "viewer")
    if task.status != "done" or not task.file_url:
        raise ApiError(30001, "导出尚未完成")
    path = Path(task.file_url)
    if not path.exists():
        raise ApiError(20001, "导出文件已丢失，请重新导出")
    _, media_type = FORMAT_META.get(task.format, (".txt", "text/plain"))
    filename = f"{session.name}_{task.format}{FORMAT_META[task.format][0]}"
    return path, filename, media_type

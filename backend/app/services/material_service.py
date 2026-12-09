"""世界观素材业务层：上传、解析、切片、索引与切片管理。"""

from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.chunking import estimate_tokens, split_text
from app.ai.parsing import ParseError, parse_document
from app.core.config import settings
from app.core.errors import ApiError
from app.db.base import async_session_factory
from app.db.models import User, WorldMaterial
from app.repositories import chunk_repo, index_repo, material_repo
from app.schemas import ChunkUpdate
from app.services import index_service, project_service, tasks

logger = logging.getLogger(__name__)

CATEGORIES = ["地理", "势力", "人物背景", "战力体系", "历史事件", "道具规则", "其他"]


def serialize_material(material: WorldMaterial) -> dict[str, Any]:
    return {
        "id": material.id,
        "project_id": material.project_id,
        "title": material.title,
        "category": material.category,
        "source_type": material.source_type,
        "parse_status": material.parse_status,
        "chunk_count": material.chunk_count,
        "error_msg": material.error_msg,
        "created_at": material.created_at.isoformat() if material.created_at else None,
    }


def serialize_chunk(chunk) -> dict[str, Any]:
    return {
        "id": chunk.id,
        "material_id": chunk.material_id,
        "project_id": chunk.project_id,
        "seq": chunk.seq,
        "content": chunk.content,
        "token_count": chunk.token_count,
        "category": chunk.category,
        "importance": chunk.importance,
        "enabled": chunk.enabled,
        "related_characters": chunk.related_characters or [],
        "index_version": chunk.index_version,
    }


async def upload(
    db: AsyncSession,
    user: User,
    project_id: int,
    title: str,
    category: str,
    filename: str,
    data: bytes,
) -> dict[str, Any]:
    await project_service.ensure_access(db, user, project_id, "editor")
    suffix = Path(filename).suffix.lower().lstrip(".")
    if suffix not in settings.allowed_extensions:
        raise ApiError(20002, f"仅支持 {', '.join(settings.allowed_extensions)} 格式")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise ApiError(20002, f"文件超过 {settings.max_upload_mb}MB 上限")
    if not data:
        raise ApiError(20002, "文件为空")

    directory = Path(settings.upload_dir).resolve() / f"project_{project_id}"
    directory.mkdir(parents=True, exist_ok=True)
    stored = directory / f"{uuid.uuid4().hex}.{suffix}"
    stored.write_bytes(data)

    material = await material_repo.create(
        db, project_id, title or Path(filename).stem, category or "其他", suffix, str(stored)
    )
    material.chunk_count = 0
    await db.commit()
    await db.refresh(material)
    material_id = material.id

    await tasks.submit_task(f"parse:{material_id}", lambda: _parse_and_index(material_id))
    await db.refresh(material)
    return serialize_material(material)


async def _parse_and_index(material_id: int) -> None:
    async with async_session_factory() as db:
        material = await material_repo.get(db, material_id)
        if material is None:
            return
        material.parse_status = "parsing"
        material.error_msg = None
        project_id = material.project_id
        category = material.category
        source_type = material.source_type
        file_path = material.file_url
        await db.commit()

    try:
        text = await asyncio.to_thread(parse_document, Path(file_path), source_type)
        chunks = split_text(text, source_type)
        if not chunks:
            raise ParseError("解析结果为空")
        async with async_session_factory() as db:
            material = await material_repo.get(db, material_id)
            if material is None:
                return
            await chunk_repo.replace_for_material(
                db, material_id, project_id, category, chunks
            )
            material.parse_status = "done"
            material.chunk_count = len(chunks)
            material.error_msg = None
            await db.commit()
        await index_service.request_index(project_id)
    except Exception as exc:
        logger.warning("素材解析失败 material=%s: %s", material_id, exc)
        async with async_session_factory() as db:
            material = await material_repo.get(db, material_id)
            if material is not None:
                material.parse_status = "failed"
                material.error_msg = str(exc)[:500]
                await db.commit()


async def list_materials(db: AsyncSession, user: User, project_id: int) -> list[dict]:
    await project_service.ensure_access(db, user, project_id)
    materials = await material_repo.list_by_project(db, project_id)
    return [serialize_material(item) for item in materials]


async def _get_material_for_user(
    db: AsyncSession, user: User, material_id: int, min_role: str
) -> WorldMaterial:
    material = await material_repo.get(db, material_id)
    if material is None:
        raise ApiError(20001, "素材不存在")
    await project_service.ensure_access(db, user, material.project_id, min_role)
    return material


async def get_material(db: AsyncSession, user: User, material_id: int) -> dict:
    material = await _get_material_for_user(db, user, material_id, "viewer")
    return serialize_material(material)


async def delete_material(db: AsyncSession, user: User, material_id: int) -> None:
    material = await _get_material_for_user(db, user, material_id, "editor")
    project_id = material.project_id
    await chunk_repo.delete_by_material(db, material_id)
    Path(material.file_url).unlink(missing_ok=True)
    await material_repo.delete(db, material)
    await db.commit()
    await index_service.request_index(project_id)


async def reparse_material(db: AsyncSession, user: User, material_id: int) -> dict:
    material = await _get_material_for_user(db, user, material_id, "editor")
    material.parse_status = "pending"
    material.error_msg = None
    await db.commit()
    material_id = material.id
    await tasks.submit_task(f"parse:{material_id}", lambda: _parse_and_index(material_id))
    return serialize_material(material)


async def list_chunks(db: AsyncSession, user: User, material_id: int) -> list[dict]:
    await _get_material_for_user(db, user, material_id, "viewer")
    chunks = await chunk_repo.list_by_material(db, material_id)
    return [serialize_chunk(item) for item in chunks]


async def update_chunk(
    db: AsyncSession, user: User, chunk_id: int, payload: ChunkUpdate
) -> dict:
    chunk = await chunk_repo.get(db, chunk_id)
    if chunk is None:
        raise ApiError(20001, "切片不存在")
    await project_service.ensure_access(db, user, chunk.project_id, "editor")

    data = payload.model_dump(exclude_unset=True)
    if "content" in data:
        content = data.pop("content").strip()
        if not content:
            raise ApiError(20002, "切片内容不能为空")
        chunk.content = content
        chunk.token_count = estimate_tokens(content)
        await chunk_repo.delete_vectors_for_chunk(db, chunk.id)
    if "importance" in data:
        chunk.importance = max(1, min(5, int(data.pop("importance"))))
    if "enabled" in data:
        chunk.enabled = bool(data.pop("enabled"))
    if "related_characters" in data:
        chunk.related_characters = data.pop("related_characters")
    if "category" in data:
        chunk.category = data.pop("category")
    await db.commit()
    await index_service.request_index(chunk.project_id)
    return serialize_chunk(chunk)


async def list_index_jobs(db: AsyncSession, user: User, project_id: int) -> list[dict]:
    await project_service.ensure_access(db, user, project_id)
    jobs = await index_repo.list_jobs(db, project_id)
    return [
        {
            "id": job.id,
            "index_version": job.index_version,
            "status": job.status,
            "total_chunks": job.total_chunks,
            "error_msg": job.error_msg,
            "started_at": job.started_at.isoformat() if job.started_at else None,
            "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        }
        for job in jobs
    ]


async def request_index(db: AsyncSession, user: User, project_id: int) -> dict:
    await project_service.ensure_access(db, user, project_id, "editor")
    await index_service.request_index(project_id)
    return {"accepted": True, "task_id": f"index:project:{project_id}"}

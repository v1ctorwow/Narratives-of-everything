from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.response import ok
from app.db.models import User
from app.schemas import ChunkUpdate
from app.services import material_service, project_service, retrieval_service

router = APIRouter(tags=["world"])


@router.post("/materials")
async def upload_material(
    project_id: int = Form(...),
    title: str = Form(""),
    category: str = Form("其他"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    data = await file.read()
    return ok(
        await material_service.upload(
            db, user, project_id, title, category, file.filename or "未命名", data
        )
    )


@router.get("/materials")
async def list_materials(
    project_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await material_service.list_materials(db, user, project_id))


@router.get("/materials/{material_id}")
async def get_material(
    material_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await material_service.get_material(db, user, material_id))


@router.delete("/materials/{material_id}")
async def delete_material(
    material_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await material_service.delete_material(db, user, material_id)
    return ok(None)


@router.post("/materials/{material_id}/reparse")
async def reparse_material(
    material_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await material_service.reparse_material(db, user, material_id))


@router.get("/chunks")
async def list_chunks(
    material_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await material_service.list_chunks(db, user, material_id))


@router.put("/chunks/{chunk_id}")
async def update_chunk(
    chunk_id: int,
    payload: ChunkUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await material_service.update_chunk(db, user, chunk_id, payload))


@router.post("/projects/{project_id}/index_jobs")
async def create_index_job(
    project_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await material_service.request_index(db, user, project_id))


@router.get("/projects/{project_id}/index_jobs")
async def list_index_jobs(
    project_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await material_service.list_index_jobs(db, user, project_id))


@router.get("/projects/{project_id}/retrieval")
async def debug_retrieval(
    project_id: int,
    q: str = Query(..., min_length=1, max_length=500),
    top_k: int = Query(default=5, ge=1, le=20),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await project_service.ensure_access(db, user, project_id)
    hits = await retrieval_service.debug_retrieve(db, project_id, q, top_k)
    return ok({"query": q, "hits": hits})

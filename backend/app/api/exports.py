from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.response import ok
from app.db.models import User
from app.schemas import ExportIn
from app.services import export_service

router = APIRouter(tags=["exports"])


@router.post("/sessions/{session_id}/exports")
async def create_export(
    session_id: int,
    payload: ExportIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await export_service.create_export(db, user, session_id, payload))


@router.get("/sessions/{session_id}/exports")
async def list_exports(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await export_service.list_exports(db, user, session_id))


@router.get("/exports/{export_id}/download")
async def download_export(
    export_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    path, filename, media_type = await export_service.get_download(db, user, export_id)
    return FileResponse(path, filename=filename, media_type=media_type)

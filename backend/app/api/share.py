from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.response import ok
from app.db.models import User
from app.schemas import ShareLinkIn
from app.services import share_service

router = APIRouter(tags=["share"])


@router.post("/projects/{project_id}/share_links")
async def create_share_link(
    project_id: int,
    payload: ShareLinkIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await share_service.create_link(db, user, project_id, payload))


@router.get("/projects/{project_id}/share_links")
async def list_share_links(
    project_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await share_service.list_links(db, user, project_id))


@router.delete("/share_links/{link_id}")
async def revoke_share_link(
    link_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await share_service.revoke_link(db, user, link_id)
    return ok(None)


@router.get("/share/{token}")
async def resolve_share_link(token: str, db: AsyncSession = Depends(get_db)):
    return ok(await share_service.resolve(db, token))

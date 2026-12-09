from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.response import ok
from app.db.models import User
from app.schemas import CharacterIn, CharacterUpdate, MemoryUpdate
from app.services import character_service, memory_service

router = APIRouter(prefix="/characters", tags=["characters"])


@router.post("")
async def create_character(
    payload: CharacterIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await character_service.create_character(db, user, payload))


@router.get("")
async def list_characters(
    project_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await character_service.list_characters(db, user, project_id))


@router.get("/{character_id}")
async def get_character(
    character_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await character_service.get_character(db, user, character_id))


@router.put("/{character_id}")
async def update_character(
    character_id: int,
    payload: CharacterUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await character_service.update_character(db, user, character_id, payload))


@router.get("/{character_id}/versions")
async def list_versions(
    character_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await character_service.list_versions(db, user, character_id))


@router.get("/{character_id}/memories")
async def list_memories(
    character_id: int,
    branch_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await memory_service.list_memories(db, user, character_id, branch_id))


@router.put("/{character_id}/memories/{memory_id}")
async def update_memory(
    character_id: int,
    memory_id: int,
    payload: MemoryUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(
        await memory_service.update_memory(
            db, user, memory_id, payload, character_id=character_id
        )
    )

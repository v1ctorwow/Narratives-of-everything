from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.response import ok
from app.db.models import User
from app.schemas import BranchActionIn, BranchUpdate, ForkIn, InterveneIn, RoundIn, SessionIn
from app.services import intervention_service, story_service

router = APIRouter(prefix="/sessions", tags=["sessions"])


@router.post("")
async def create_session(
    payload: SessionIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.create_session(db, user, payload))


@router.get("")
async def list_sessions(
    project_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.list_sessions(db, user, project_id))


@router.get("/{session_id}")
async def get_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.get_session(db, user, session_id))


@router.delete("/{session_id}")
async def delete_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await story_service.delete_session(db, user, session_id)
    return ok(None)


@router.post("/{session_id}/start")
async def start_session(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.start_session(db, user, session_id))


@router.post("/{session_id}/next_round")
async def next_round(
    session_id: int,
    payload: RoundIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.next_round(db, user, session_id, payload.branch_id))


@router.post("/{session_id}/pause")
async def pause_session(
    session_id: int,
    payload: BranchActionIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.pause_session(db, user, session_id, payload.branch_id))


@router.post("/{session_id}/stop")
async def stop_session(
    session_id: int,
    payload: BranchActionIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.stop_session(db, user, session_id, payload.branch_id))


@router.get("/{session_id}/branches")
async def list_branches(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.list_branches(db, user, session_id))


@router.post("/{session_id}/intervene")
async def intervene(
    session_id: int,
    payload: InterveneIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await intervention_service.intervene(db, user, session_id, payload))


@router.post("/{session_id}/branches/{branch_id}/fork")
async def fork_branch(
    session_id: int,
    branch_id: int,
    payload: ForkIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(
        await intervention_service.fork_at_node(db, user, session_id, branch_id, payload)
    )


@router.put("/{session_id}/branches/{branch_id}")
async def update_branch(
    session_id: int,
    branch_id: int,
    payload: BranchUpdate,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(
        await intervention_service.update_branch(db, user, session_id, branch_id, payload)
    )


@router.get("/{session_id}/tree")
async def get_tree(
    session_id: int,
    branch_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.get_tree(db, user, session_id, branch_id))


@router.get("/{session_id}/relations")
async def get_relations(
    session_id: int,
    branch_id: int = Query(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.get_relations(db, user, session_id, branch_id))


@router.get("/{session_id}/graph")
async def get_graph(
    session_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.get_graph(db, user, session_id))


@router.get("/{session_id}/stats")
async def get_stats(
    session_id: int,
    branch_id: int | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return ok(await story_service.get_stats(db, user, session_id, branch_id))

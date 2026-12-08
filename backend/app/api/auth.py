from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.core.response import ok
from app.schemas import LoginIn, RefreshIn, RegisterIn
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register")
async def register(payload: RegisterIn, db: AsyncSession = Depends(get_db)):
    return ok(await auth_service.register(db, payload))


@router.post("/login")
async def login(payload: LoginIn, db: AsyncSession = Depends(get_db)):
    return ok(await auth_service.login(db, payload))


@router.post("/refresh")
async def refresh(payload: RefreshIn):
    return ok(await auth_service.refresh(payload.refresh_token))


@router.post("/logout")
async def logout():
    # 无状态 JWT，登出由前端丢弃令牌；后续可加 Redis 黑名单
    return ok(None)

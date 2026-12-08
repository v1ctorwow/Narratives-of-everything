"""认证业务层。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.models import User
from app.repositories import user_repo
from app.schemas import LoginIn, RegisterIn


async def register(db: AsyncSession, payload: RegisterIn) -> dict:
    if await user_repo.get_by_username(db, payload.username):
        raise ApiError(20002, "用户名已存在")
    if payload.email and await user_repo.get_by_email(db, payload.email):
        raise ApiError(20002, "邮箱已被注册")
    user = await user_repo.create(
        db, payload.username, hash_password(payload.password), payload.email
    )
    await db.commit()
    return {
        "user": {"id": user.id, "username": user.username},
        "access_token": create_access_token(user.id),
        "refresh_token": create_refresh_token(user.id),
        "token_type": "bearer",
    }


async def login(db: AsyncSession, payload: LoginIn) -> dict:
    user = await user_repo.get_by_username(db, payload.username)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise ApiError(10001, "用户名或密码错误")
    if user.status != 1:
        raise ApiError(10003, "用户已禁用")
    return {
        "access_token": create_access_token(user.id),
        "refresh_token": create_refresh_token(user.id),
        "token_type": "bearer",
    }


async def refresh(refresh_token: str) -> dict:
    user_id = decode_token(refresh_token, expected_type="refresh")
    return {"access_token": create_access_token(user_id), "token_type": "bearer"}


async def get_user_from_token(db: AsyncSession, token: str) -> User:
    user_id = decode_token(token, expected_type="access")
    user = await user_repo.get_by_id(db, user_id)
    if user is None or user.status != 1:
        raise ApiError(10001, "用户不存在或已禁用")
    return user

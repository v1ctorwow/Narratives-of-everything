from __future__ import annotations

from collections.abc import AsyncIterator

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import extract_bearer
from app.db.base import async_session_factory
from app.db.models import User
from app.services import auth_service, project_service

bearer_scheme = HTTPBearer(auto_error=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with async_session_factory() as session:
        yield session


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    return await auth_service.get_user_from_token(db, extract_bearer(credentials))


async def require_project_access(
    db: AsyncSession, project_id: int, user: User, min_role: str = "viewer"
) -> str:
    return await project_service.ensure_access(db, user, project_id, min_role)

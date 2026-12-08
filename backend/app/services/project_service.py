"""项目业务层：业务规则、权限判定与响应序列化。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.models import Project, User
from app.repositories import project_repo
from app.schemas import ProjectIn, ProjectUpdate

_ROLE_WEIGHT = {"viewer": 1, "editor": 2, "owner": 3}


def serialize(project: Project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "visibility": project.visibility,
        "active_index_version": project.active_index_version,
        "created_at": project.created_at.isoformat() if project.created_at else None,
    }


async def get_role(db: AsyncSession, project_id: int, user: User) -> str:
    project = await project_repo.get(db, project_id)
    if project is None:
        raise ApiError(20001, "项目不存在")
    if project.owner_id == user.id:
        return "owner"
    member = await project_repo.get_member(db, project_id, user.id)
    if member is None:
        raise ApiError(10003, "无权访问该项目")
    return member.role


async def ensure_access(
    db: AsyncSession, user: User, project_id: int, min_role: str = "viewer"
) -> str:
    role = await get_role(db, project_id, user)
    if _ROLE_WEIGHT[role] < _ROLE_WEIGHT[min_role]:
        raise ApiError(10003, "权限不足")
    return role


async def list_projects(db: AsyncSession, user: User) -> list[dict]:
    projects = await project_repo.list_for_user(db, user.id)
    return [serialize(p) for p in projects]


async def create_project(db: AsyncSession, user: User, payload: ProjectIn) -> dict:
    project = await project_repo.create(
        db, user.id, payload.name, payload.description, payload.visibility
    )
    await db.commit()
    await db.refresh(project)
    return serialize(project)


async def get_project(db: AsyncSession, user: User, project_id: int) -> dict:
    await ensure_access(db, user, project_id)
    project = await project_repo.get(db, project_id)
    if project is None:
        raise ApiError(20001, "项目不存在")
    return serialize(project)


async def update_project(
    db: AsyncSession, user: User, project_id: int, payload: ProjectUpdate
) -> dict:
    await ensure_access(db, user, project_id, "editor")
    project = await project_repo.get(db, project_id)
    if project is None:
        raise ApiError(20001, "项目不存在")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, field, value)
    await db.commit()
    await db.refresh(project)
    return serialize(project)


async def delete_project(db: AsyncSession, user: User, project_id: int) -> None:
    await ensure_access(db, user, project_id, "owner")
    project = await project_repo.get(db, project_id)
    if project is None:
        raise ApiError(20001, "项目不存在")
    await project_repo.delete(db, project)
    await db.commit()

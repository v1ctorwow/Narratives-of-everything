"""项目与成员数据访问层。"""

from __future__ import annotations

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Project, ProjectMember


async def list_for_user(db: AsyncSession, user_id: int) -> list[Project]:
    member_ids = select(ProjectMember.project_id).where(ProjectMember.user_id == user_id)
    result = await db.scalars(
        select(Project)
        .where(or_(Project.owner_id == user_id, Project.id.in_(member_ids)))
        .order_by(Project.id.desc())
    )
    return list(result)


async def get(db: AsyncSession, project_id: int) -> Project | None:
    return await db.get(Project, project_id)


async def create(
    db: AsyncSession,
    owner_id: int,
    name: str,
    description: str,
    visibility: str,
) -> Project:
    project = Project(
        owner_id=owner_id, name=name, description=description, visibility=visibility
    )
    db.add(project)
    await db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=owner_id, role="owner"))
    await db.flush()
    return project


async def get_member(db: AsyncSession, project_id: int, user_id: int) -> ProjectMember | None:
    return await db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
        )
    )


async def delete(db: AsyncSession, project: Project) -> None:
    await db.delete(project)

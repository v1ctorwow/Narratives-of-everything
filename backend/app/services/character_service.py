"""角色业务层：人设版本化与序列化。"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.db.models import Character, CharacterVersion, User
from app.repositories import character_repo
from app.schemas import CharacterIn, CharacterUpdate
from app.services import project_service

_PERSONA_FIELDS = ("personality", "background", "goal", "speech_style", "faction", "catchphrases")


def serialize(char: Character, version: CharacterVersion | None) -> dict:
    return {
        "id": char.id,
        "project_id": char.project_id,
        "name": char.name,
        "is_active": char.is_active,
        "version": version.version if version else 0,
        "personality": version.personality if version else "",
        "background": version.background if version else "",
        "goal": version.goal if version else "",
        "speech_style": version.speech_style if version else "",
        "faction": version.faction if version else "",
        "catchphrases": version.catchphrases if version else [],
    }


async def create_character(db: AsyncSession, user: User, payload: CharacterIn) -> dict:
    await project_service.ensure_access(db, user, payload.project_id, "editor")
    persona = {
        "personality": payload.personality,
        "background": payload.background,
        "goal": payload.goal,
        "speech_style": payload.speech_style,
        "faction": payload.faction,
        "catchphrases": payload.catchphrases,
        "template_key": payload.template_key,
    }
    char, version = await character_repo.create_with_version(
        db, payload.project_id, payload.name, persona
    )
    await db.commit()
    return serialize(char, version)


async def list_characters(db: AsyncSession, user: User, project_id: int) -> list[dict]:
    await project_service.ensure_access(db, user, project_id)
    rows = await character_repo.list_by_project(db, project_id)
    return [serialize(char, version) for char, version in rows]


async def get_character(db: AsyncSession, user: User, character_id: int) -> dict:
    char = await character_repo.get(db, character_id)
    if char is None:
        raise ApiError(20001, "角色不存在")
    await project_service.ensure_access(db, user, char.project_id)
    version = await character_repo.get_version(db, char.current_version_id)
    return serialize(char, version)


async def update_character(
    db: AsyncSession, user: User, character_id: int, payload: CharacterUpdate
) -> dict:
    char = await character_repo.get(db, character_id)
    if char is None:
        raise ApiError(20001, "角色不存在")
    await project_service.ensure_access(db, user, char.project_id, "editor")

    data = payload.model_dump(exclude_unset=True)
    if "name" in data:
        char.name = data.pop("name")
    if "is_active" in data:
        char.is_active = data.pop("is_active")

    version = await character_repo.get_version(db, char.current_version_id)
    if any(field in data for field in _PERSONA_FIELDS):
        version = await character_repo.add_version(db, char, version, data)

    await db.commit()
    return serialize(char, version)


async def list_versions(db: AsyncSession, user: User, character_id: int) -> list[dict]:
    char = await character_repo.get(db, character_id)
    if char is None:
        raise ApiError(20001, "角色不存在")
    await project_service.ensure_access(db, user, char.project_id)
    versions = await character_repo.list_versions(db, character_id)
    return [
        {
            "id": v.id,
            "version": v.version,
            "personality": v.personality,
            "goal": v.goal,
            "created_at": v.created_at.isoformat() if v.created_at else None,
        }
        for v in versions
    ]

"""角色与人设版本数据访问层。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Character, CharacterVersion


async def list_by_project(db: AsyncSession, project_id: int) -> list[tuple[Character, CharacterVersion | None]]:
    rows = (
        await db.execute(
            select(Character, CharacterVersion)
            .join(
                CharacterVersion,
                Character.current_version_id == CharacterVersion.id,
                isouter=True,
            )
            .where(Character.project_id == project_id)
            .order_by(Character.id)
        )
    ).all()
    return [(char, version) for char, version in rows]


async def get(db: AsyncSession, character_id: int) -> Character | None:
    return await db.get(Character, character_id)


async def get_version(db: AsyncSession, version_id: int | None) -> CharacterVersion | None:
    if version_id is None:
        return None
    return await db.get(CharacterVersion, version_id)


async def list_versions(db: AsyncSession, character_id: int) -> list[CharacterVersion]:
    result = await db.scalars(
        select(CharacterVersion)
        .where(CharacterVersion.character_id == character_id)
        .order_by(CharacterVersion.version.desc())
    )
    return list(result)


async def create_with_version(
    db: AsyncSession,
    project_id: int,
    name: str,
    persona: dict,
) -> tuple[Character, CharacterVersion]:
    char = Character(project_id=project_id, name=name)
    db.add(char)
    await db.flush()
    version = CharacterVersion(character_id=char.id, version=1, **persona)
    db.add(version)
    await db.flush()
    char.current_version_id = version.id
    await db.flush()
    return char, version


async def add_version(
    db: AsyncSession, char: Character, base: CharacterVersion | None, persona: dict
) -> CharacterVersion:
    version = CharacterVersion(
        character_id=char.id,
        version=(base.version if base else 0) + 1,
        personality=persona.get("personality", base.personality if base else ""),
        background=persona.get("background", base.background if base else ""),
        goal=persona.get("goal", base.goal if base else ""),
        speech_style=persona.get("speech_style", base.speech_style if base else ""),
        faction=persona.get("faction", base.faction if base else ""),
        catchphrases=persona.get("catchphrases", base.catchphrases if base else []),
        template_key=base.template_key if base else "custom",
    )
    db.add(version)
    await db.flush()
    char.current_version_id = version.id
    return version

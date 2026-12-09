from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------- 认证 ----------
class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=32)
    password: str = Field(min_length=6, max_length=64)
    email: str | None = Field(default=None, max_length=128)


class LoginIn(BaseModel):
    username: str
    password: str


class RefreshIn(BaseModel):
    refresh_token: str


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


# ---------- 项目 ----------
class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    description: str = ""
    visibility: Literal["private", "public"] = "private"


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    description: str | None = None
    visibility: Literal["private", "public"] | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    visibility: str
    created_at: datetime | None = None


# ---------- 角色 ----------
class CharacterIn(BaseModel):
    project_id: int
    name: str = Field(min_length=1, max_length=64)
    personality: str = ""
    background: str = ""
    goal: str = ""
    speech_style: str = ""
    faction: str = ""
    catchphrases: list[str] = Field(default_factory=list)
    template_key: str = "custom"


class CharacterUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    is_active: bool | None = None
    personality: str | None = None
    background: str | None = None
    goal: str | None = None
    speech_style: str | None = None
    faction: str | None = None
    catchphrases: list[str] | None = None


class CharacterOut(BaseModel):
    id: int
    project_id: int
    name: str
    is_active: bool
    personality: str = ""
    background: str = ""
    goal: str = ""
    speech_style: str = ""
    faction: str = ""
    catchphrases: list[str] = Field(default_factory=list)
    version: int = 1

# ---------- 会话 / 剧情 ----------
class SessionIn(BaseModel):
    project_id: int
    name: str = Field(default="新推演", max_length=64)
    mode: Literal["manual", "auto"] = "manual"
    max_rounds: int = 50
    initial_scene: str = "未知之地"
    character_ids: list[int] = Field(default_factory=list)
    max_chars_per_round: int = 3


class SessionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    project_id: int
    name: str
    mode: str
    status: str
    max_rounds: int
    settings: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime | None = None


class BranchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    parent_branch_id: int | None
    fork_node_id: int | None
    name: str
    scene: str = ""
    is_main: bool


class NodeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    branch_id: int
    parent_node_id: int | None
    round: int
    seq: int
    node_type: str
    speaker_type: str
    speaker_id: int | None
    content: str
    payload: dict[str, Any] = Field(default_factory=dict)
    visibility: str


class RoundIn(BaseModel):
    branch_id: int
    client_round: int | None = None


class BranchActionIn(BaseModel):
    branch_id: int


class TaskAccepted(BaseModel):
    task_id: str
    accepted: bool = True


class TreeOut(BaseModel):
    branches: list[BranchOut]
    nodes: list[NodeOut]


class InterveneIn(BaseModel):
    branch_id: int
    mode: Literal["god", "command"] = "god"
    target_char_id: int | None = None
    text: str = Field(min_length=1, max_length=1000)


class ForkIn(BaseModel):
    node_id: int
    name: str | None = Field(default=None, max_length=64)


class BranchUpdate(BaseModel):
    name: str | None = Field(default=None, max_length=64)
    is_main: bool | None = None


class ChunkUpdate(BaseModel):
    content: str | None = None
    importance: int | None = Field(default=None, ge=1, le=5)
    enabled: bool | None = None
    related_characters: list[int] | None = None
    category: str | None = None


class MemoryUpdate(BaseModel):
    content: str | None = Field(default=None, min_length=1)
    importance: int | None = Field(default=None, ge=1, le=5)


class ExportIn(BaseModel):
    branch_id: int
    format: Literal["txt", "md", "script", "json"] = "md"
    start_round: int | None = Field(default=None, ge=1)
    end_round: int | None = Field(default=None, ge=1)


class ShareLinkIn(BaseModel):
    scope: Literal["project", "session"] = "session"
    target_id: int
    expire_days: int | None = Field(default=7, ge=1, le=365)

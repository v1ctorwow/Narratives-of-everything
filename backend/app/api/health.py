from __future__ import annotations

import time

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai.llm import using_fake_llm
from app.api.deps import get_db
from app.core.config import settings
from app.core.response import ok

router = APIRouter(tags=["health"])


@router.get("/health")
async def health(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    return ok(
        {
            "status": "ok" if db_ok else "degraded",
            "env": settings.env,
            "db": "up" if db_ok else "down",
            "llm": "fake" if using_fake_llm() else settings.llm_model,
            "ts": int(time.time() * 1000),
        }
    )

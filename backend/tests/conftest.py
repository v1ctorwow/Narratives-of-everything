from __future__ import annotations

import os
from pathlib import Path

TEST_DB = Path(__file__).parent / "test_narratives.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB.as_posix()}"
os.environ["ENV"] = "test"
os.environ["RUN_TASKS_INLINE"] = "true"
os.environ["LLM_API_KEY"] = ""
os.environ["JWT_SECRET"] = "test-secret"

import pytest  # noqa: E402
from app.db.base import init_db  # noqa: E402
from app.main import app  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402


@pytest.fixture(autouse=True)
async def prepare_db():
    await init_db()
    yield


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client

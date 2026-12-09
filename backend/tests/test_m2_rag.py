from __future__ import annotations

from app.db.base import async_session_factory
from app.db.models import RetrievalLog
from httpx import AsyncClient
from sqlalchemy import func, select

SETTING_TEXT = """# 北境设定

北境铁律：雪夜不得点燃红色灯笼，违者会被巡夜人带走。

势力分布：北境由三族共治，沈家掌刑律，白家掌药庐，裴氏行商往来各地。

地理：破庙位于北境旧道尽头，供桌后有一条通往后山的小径。
"""


async def _bootstrap(client: AsyncClient, username: str) -> tuple[str, int, list[int]]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "secret123"},
    )
    token = resp.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = (
        await client.post(
            "/api/v1/projects", json={"name": "RAG 测试项目"}, headers=headers
        )
    ).json()["data"]
    char_ids = []
    for name, goal in [("沈砚", "查清北境旧案"), ("白露", "守住药庐")]:
        data = (
            await client.post(
                "/api/v1/characters",
                json={"project_id": project["id"], "name": name, "goal": goal},
                headers=headers,
            )
        ).json()["data"]
        char_ids.append(data["id"])
    return token, project["id"], char_ids


async def test_upload_parse_index_and_retrieve(client: AsyncClient):
    token, project_id, char_ids = await _bootstrap(client, "rag_author")
    headers = {"Authorization": f"Bearer {token}"}

    resp = await client.post(
        "/api/v1/materials",
        data={"project_id": str(project_id), "title": "北境设定", "category": "势力"},
        files={"file": ("beijing.txt", SETTING_TEXT.encode("utf-8"), "text/plain")},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    material = resp.json()["data"]

    detail = (
        await client.get(f"/api/v1/materials/{material['id']}", headers=headers)
    ).json()["data"]
    assert detail["parse_status"] == "done", detail
    assert detail["chunk_count"] >= 1

    chunks = (
        await client.get(
            f"/api/v1/chunks?material_id={material['id']}", headers=headers
        )
    ).json()["data"]
    assert chunks and any("北境铁律" in chunk["content"] for chunk in chunks)

    jobs = (
        await client.get(f"/api/v1/projects/{project_id}/index_jobs", headers=headers)
    ).json()["data"]
    assert any(job["status"] == "done" for job in jobs), jobs

    hits = (
        await client.get(
            f"/api/v1/projects/{project_id}/retrieval",
            params={"q": "雪夜 红灯笼 铁律", "top_k": 5},
            headers=headers,
        )
    ).json()["data"]["hits"]
    assert hits, "检索应有命中"
    assert any("北境铁律" in hit["content"] for hit in hits)

    # 创建会话并推一轮，角色 Prompt 注入世界观后应引用设定
    session = (
        await client.post(
            "/api/v1/sessions",
            json={
                "project_id": project_id,
                "name": "RAG 推演",
                "mode": "manual",
                "max_rounds": 3,
                "initial_scene": "破庙",
                "character_ids": char_ids,
            },
            headers=headers,
        )
    ).json()["data"]
    start = await client.post(
        f"/api/v1/sessions/{session['id']}/start", headers=headers
    )
    assert start.status_code == 200, start.text

    tree = (
        await client.get(f"/api/v1/sessions/{session['id']}/tree", headers=headers)
    ).json()["data"]
    contents = " ".join(node["content"] for node in tree["nodes"])
    assert "北境铁律" in contents or "红灯笼" in contents, contents

    async with async_session_factory() as db:
        log_count = await db.scalar(select(func.count()).select_from(RetrievalLog))
    assert int(log_count or 0) >= 1


async def test_disable_chunk_removes_it_from_retrieval(client: AsyncClient):
    token, project_id, _ = await _bootstrap(client, "rag_disable")
    headers = {"Authorization": f"Bearer {token}"}
    resp = await client.post(
        "/api/v1/materials",
        data={"project_id": str(project_id), "title": "地理设定", "category": "地理"},
        files={"file": ("geo.md", SETTING_TEXT.encode("utf-8"), "text/markdown")},
        headers=headers,
    )
    material_id = resp.json()["data"]["id"]

    chunks = (
        await client.get(f"/api/v1/chunks?material_id={material_id}", headers=headers)
    ).json()["data"]
    for chunk in chunks:
        await client.put(
            f"/api/v1/chunks/{chunk['id']}",
            json={"enabled": False},
            headers=headers,
        )

    hits = (
        await client.get(
            f"/api/v1/projects/{project_id}/retrieval",
            params={"q": "北境铁律", "top_k": 5},
            headers=headers,
        )
    ).json()["data"]["hits"]
    assert hits == []

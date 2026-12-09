from __future__ import annotations

import json

from httpx import AsyncClient


async def _bootstrap(client: AsyncClient, username: str, max_rounds: int = 5):
    register = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "secret123"},
    )
    token = register.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = (
        await client.post(
            "/api/v1/projects", json={"name": "导出测试项目"}, headers=headers
        )
    ).json()["data"]
    char_ids = []
    for name, goal in [("沈砚", "查清旧案"), ("白露", "守住药庐")]:
        data = (
            await client.post(
                "/api/v1/characters",
                json={"project_id": project["id"], "name": name, "goal": goal},
                headers=headers,
            )
        ).json()["data"]
        char_ids.append(data["id"])
    session = (
        await client.post(
            "/api/v1/sessions",
            json={
                "project_id": project["id"],
                "name": "导出推演",
                "mode": "manual",
                "max_rounds": max_rounds,
                "initial_scene": "破庙",
                "character_ids": char_ids,
            },
            headers=headers,
        )
    ).json()["data"]
    start = (
        await client.post(f"/api/v1/sessions/{session['id']}/start", headers=headers)
    ).json()["data"]
    await client.post(
        f"/api/v1/sessions/{session['id']}/next_round",
        json={"branch_id": start["branch_id"]},
        headers=headers,
    )
    return token, project["id"], session["id"], start["branch_id"], char_ids


async def test_export_four_formats_and_stats(client: AsyncClient):
    token, _, session_id, branch_id, _ = await _bootstrap(client, "m5_export")
    headers = {"Authorization": f"Bearer {token}"}

    contents = {}
    for fmt in ["txt", "md", "script", "json"]:
        created = (
            await client.post(
                f"/api/v1/sessions/{session_id}/exports",
                json={"branch_id": branch_id, "format": fmt},
                headers=headers,
            )
        ).json()["data"]
        assert created["status"] == "done", created
        assert created["download_url"]

        download = await client.get(
            f"/api/v1/exports/{created['id']}/download", headers=headers
        )
        assert download.status_code == 200, download.text
        contents[fmt] = download.text

    assert "第 1 轮" in contents["txt"]
    assert "## 第 1 轮" in contents["md"]
    assert "【第 1 轮】" in contents["script"]
    payload = json.loads(contents["json"])
    assert payload["nodes"] and payload["branch"]["id"] == branch_id

    stats = (
        await client.get(f"/api/v1/sessions/{session_id}/stats", headers=headers)
    ).json()["data"]
    assert stats["branches"] >= 1
    assert stats["rounds"] == 2
    assert isinstance(stats["events"], list)


async def test_share_link_read_only_access(client: AsyncClient):
    token, project_id, session_id, _, _ = await _bootstrap(client, "m5_share")
    headers = {"Authorization": f"Bearer {token}"}

    created = (
        await client.post(
            f"/api/v1/projects/{project_id}/share_links",
            json={"scope": "session", "target_id": session_id, "expire_days": 7},
            headers=headers,
        )
    ).json()["data"]
    assert created["token"]
    assert created["url"].startswith("/share/")

    public = await client.get(f"/api/v1/share/{created['token']}")
    assert public.status_code == 200, public.text
    data = public.json()["data"]
    assert data["scope"] == "session"
    assert data["project"]["name"] == "导出测试项目"
    assert data["nodes"]
    assert data["stats"]["rounds"] >= 1

    links = (
        await client.get(f"/api/v1/projects/{project_id}/share_links", headers=headers)
    ).json()["data"]
    assert len(links) == 1

    revoke = await client.delete(f"/api/v1/share_links/{created['id']}", headers=headers)
    assert revoke.status_code == 200
    missing = await client.get(f"/api/v1/share/{created['token']}")
    assert missing.status_code == 404


async def test_long_term_memory_summary(client: AsyncClient):
    token, _, session_id, branch_id, char_ids = await _bootstrap(
        client, "m5_summary", max_rounds=10
    )
    headers = {"Authorization": f"Bearer {token}"}
    for _ in range(8):
        resp = await client.post(
            f"/api/v1/sessions/{session_id}/next_round",
            json={"branch_id": branch_id},
            headers=headers,
        )
        assert resp.status_code == 200, resp.text

    memories: list[dict] = []
    for character_id in char_ids:
        data = (
            await client.get(
                f"/api/v1/characters/{character_id}/memories",
                params={"branch_id": branch_id},
                headers=headers,
            )
        ).json()["data"]
        memories.extend(data)
    summaries = [item for item in memories if item["memory_type"] == "summary"]
    assert summaries, "第 10 轮后应生成长期记忆摘要"
    assert all(item["weight"] > 0 for item in summaries)

from __future__ import annotations

from httpx import AsyncClient


async def _bootstrap(client: AsyncClient, username: str):
    register = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "secret123"},
    )
    token = register.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = (
        await client.post(
            "/api/v1/projects", json={"name": "面板测试项目"}, headers=headers
        )
    ).json()["data"]
    char_ids = []
    for name, goal in [("沈砚", "查清旧案"), ("白露", "守住药庐")]:
        data = (
            await client.post(
                "/api/v1/characters",
                json={
                    "project_id": project["id"],
                    "name": name,
                    "personality": "冷静克制",
                    "goal": goal,
                    "faction": "北境",
                },
                headers=headers,
            )
        ).json()["data"]
        char_ids.append(data["id"])
    session = (
        await client.post(
            "/api/v1/sessions",
            json={
                "project_id": project["id"],
                "name": "面板推演",
                "mode": "manual",
                "max_rounds": 10,
                "initial_scene": "破庙",
                "character_ids": char_ids,
            },
            headers=headers,
        )
    ).json()["data"]
    start = (
        await client.post(f"/api/v1/sessions/{session['id']}/start", headers=headers)
    ).json()["data"]
    return token, project["id"], char_ids, session["id"], start["branch_id"]


async def test_memory_relation_and_graph_endpoints(client: AsyncClient):
    token, _, char_ids, session_id, branch_id = await _bootstrap(client, "m4_panel")
    headers = {"Authorization": f"Bearer {token}"}

    memories = (
        await client.get(
            f"/api/v1/characters/{char_ids[0]}/memories",
            params={"branch_id": branch_id},
            headers=headers,
        )
    ).json()["data"]
    assert memories, "推演后应有短期记忆"
    assert memories[0]["memory_type"] == "short"

    updated = (
        await client.put(
            f"/api/v1/characters/{char_ids[0]}/memories/{memories[0]['id']}",
            json={"content": "修正后的记忆：北境铁律不可破", "importance": 5},
            headers=headers,
        )
    ).json()["data"]
    assert updated["content"].startswith("修正后的记忆")
    assert updated["importance"] == 5

    relations = (
        await client.get(
            f"/api/v1/sessions/{session_id}/relations",
            params={"branch_id": branch_id},
            headers=headers,
        )
    ).json()["data"]
    assert len(relations) >= 2
    assert relations[0]["from_name"]
    assert {"affinity", "trust", "fear"} <= set(relations[0])

    graph = (
        await client.get(f"/api/v1/sessions/{session_id}/graph", headers=headers)
    ).json()["data"]
    assert graph["branches"]
    assert graph["branches"][0]["node_count"] > 0
    assert len(graph["nodes"]) == sum(item["node_count"] for item in graph["branches"])

    intervene = await client.post(
        f"/api/v1/sessions/{session_id}/intervene",
        json={
            "branch_id": branch_id,
            "mode": "god",
            "text": "场景改为「山神庙」",
        },
        headers=headers,
    )
    assert intervene.status_code == 200, intervene.text

    graph_after = (
        await client.get(f"/api/v1/sessions/{session_id}/graph", headers=headers)
    ).json()["data"]
    assert len(graph_after["branches"]) == 2
    assert any(item["parent_branch_id"] == branch_id for item in graph_after["branches"])

from __future__ import annotations

import asyncio

from httpx import AsyncClient


async def _register_and_login(client: AsyncClient, username: str = "author") -> str:
    resp = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "secret123", "email": f"{username}@test.dev"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["code"] == 0
    return body["data"]["access_token"]


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _bootstrap(client: AsyncClient, username: str = "author") -> tuple[str, int, list[int]]:
    token = await _register_and_login(client, username)
    project = (
        await client.post(
            "/api/v1/projects",
            json={"name": "测试项目", "description": "M1 冒烟"},
            headers=_auth(token),
        )
    ).json()["data"]
    char_ids = []
    for name, goal in [("沈砚", "查清灭门真相"), ("白露", "保护沈砚")]:
        resp = await client.post(
            "/api/v1/characters",
            json={
                "project_id": project["id"],
                "name": name,
                "personality": "冷静、克制",
                "background": "来自北境",
                "goal": goal,
                "speech_style": "简短",
                "faction": "北境",
            },
            headers=_auth(token),
        )
        assert resp.status_code == 200, resp.text
        char_ids.append(resp.json()["data"]["id"])
    return token, project["id"], char_ids


async def test_full_m1_round_flow(client: AsyncClient):
    token, project_id, char_ids = await _bootstrap(client)

    session_resp = await client.post(
        "/api/v1/sessions",
        json={
            "project_id": project_id,
            "name": "第一场",
            "mode": "manual",
            "max_rounds": 5,
            "initial_scene": "破庙",
            "character_ids": char_ids,
        },
        headers=_auth(token),
    )
    assert session_resp.status_code == 200, session_resp.text
    session = session_resp.json()["data"]

    start = await client.post(
        f"/api/v1/sessions/{session['id']}/start", headers=_auth(token)
    )
    assert start.status_code == 200, start.text
    branch_id = start.json()["data"]["branch_id"]

    for expected_round in range(2, 6):
        resp = await client.post(
            f"/api/v1/sessions/{session['id']}/next_round",
            json={"branch_id": branch_id, "client_round": expected_round},
            headers=_auth(token),
        )
        assert resp.status_code == 200, resp.text

    tree = (
        await client.get(f"/api/v1/sessions/{session['id']}/tree", headers=_auth(token))
    ).json()["data"]
    rounds = sorted({node["round"] for node in tree["nodes"]})
    assert rounds == [1, 2, 3, 4, 5], rounds
    node_types = {node["node_type"] for node in tree["nodes"]}
    assert "narration" in node_types
    assert "dialogue" in node_types
    # 角色行动必须由模型正常生成，不能全部降级为沉默
    assert any(
        node["speaker_type"] == "character" and node["payload"].get("status") == "ok"
        for node in tree["nodes"]
    )

    stats = (
        await client.get(f"/api/v1/sessions/{session['id']}/stats", headers=_auth(token))
    ).json()["data"]
    assert stats["rounds"] == 5
    assert stats["nodes"] >= 10

    session_after = (
        await client.get(f"/api/v1/sessions/{session['id']}", headers=_auth(token))
    ).json()["data"]
    assert session_after["status"] == "finished"

    # 结束后不允许再推进
    resp = await client.post(
        f"/api/v1/sessions/{session['id']}/next_round",
        json={"branch_id": branch_id},
        headers=_auth(token),
    )
    assert resp.status_code == 409
    assert resp.json()["code"] == 30001


async def test_next_round_blocked_while_previous_round_running(client, monkeypatch):
    """上一轮还在跑时点“下一轮”必须被拒绝，避免并发 resume 把编排卡住。"""
    token, project_id, char_ids = await _bootstrap(client, "concurrency")
    session = (
        await client.post(
            "/api/v1/sessions",
            json={
                "project_id": project_id,
                "name": "并发保护",
                "mode": "manual",
                "max_rounds": 5,
                "initial_scene": "破庙",
                "character_ids": char_ids,
            },
            headers=_auth(token),
        )
    ).json()["data"]
    branch_id = (
        await client.post(f"/api/v1/sessions/{session['id']}/start", headers=_auth(token))
    ).json()["data"]["branch_id"]

    from app.services import tasks as task_module

    pending = asyncio.get_running_loop().create_future()
    monkeypatch.setitem(task_module._tasks, f"round:{branch_id}:1", pending)
    resp = await client.post(
        f"/api/v1/sessions/{session['id']}/next_round",
        json={"branch_id": branch_id},
        headers=_auth(token),
    )
    assert resp.status_code == 429, resp.text
    assert resp.json()["code"] == 30004


async def test_auth_and_permission_guards(client: AsyncClient):
    token = await _register_and_login(client, "outsider")
    resp = await client.get("/api/v1/projects/9999", headers=_auth(token))
    assert resp.status_code == 404

    resp = await client.get("/api/v1/projects")
    assert resp.status_code == 401
    assert resp.json()["code"] == 10001

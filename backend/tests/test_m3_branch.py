from __future__ import annotations

from httpx import AsyncClient


async def _bootstrap(client: AsyncClient, username: str) -> tuple[str, int, list[int], int, int]:
    register = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": "secret123"},
    )
    token = register.json()["data"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    project = (
        await client.post(
            "/api/v1/projects", json={"name": "分支测试项目"}, headers=headers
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
                "name": "分支推演",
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


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_god_intervention_forks_and_applies_next_round(client: AsyncClient):
    token, _, _, session_id, branch_id = await _bootstrap(client, "m3_god")
    headers = _auth(token)

    original = (
        await client.get(f"/api/v1/sessions/{session_id}/tree", params={"branch_id": branch_id}, headers=headers)
    ).json()["data"]
    original_count = len(original["nodes"])

    resp = await client.post(
        f"/api/v1/sessions/{session_id}/intervene",
        json={
            "branch_id": branch_id,
            "mode": "god",
            "text": "场景改为「山神庙」，让两人避雨",
        },
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()["data"]
    new_branch_id = data["new_branch_id"]
    assert new_branch_id != branch_id
    assert data["directive"]["scene"] == "山神庙"

    # 原分支保持不变
    unchanged = (
        await client.get(f"/api/v1/sessions/{session_id}/tree", params={"branch_id": branch_id}, headers=headers)
    ).json()["data"]
    assert len(unchanged["nodes"]) == original_count
    assert all(node["branch_id"] == branch_id for node in unchanged["nodes"])

    # 新分支复制历史并追加 intervention 节点
    forked = (
        await client.get(
            f"/api/v1/sessions/{session_id}/tree", params={"branch_id": new_branch_id}, headers=headers
        )
    ).json()["data"]
    assert len(forked["nodes"]) == original_count + 1
    intervention = forked["nodes"][-1]
    assert intervention["node_type"] == "intervention"
    assert intervention["speaker_type"] == "user"
    assert intervention["visibility"] == "public"

    branches = (
        await client.get(f"/api/v1/sessions/{session_id}/branches", headers=headers)
    ).json()["data"]
    new_branch = next(item for item in branches if item["id"] == new_branch_id)
    assert new_branch["parent_branch_id"] == branch_id
    assert new_branch["is_main"] is False

    # 下一轮执行导演干预：场景切换
    next_round = await client.post(
        f"/api/v1/sessions/{session_id}/next_round",
        json={"branch_id": new_branch_id},
        headers=headers,
    )
    assert next_round.status_code == 200, next_round.text

    after = (
        await client.get(
            f"/api/v1/sessions/{session_id}/tree", params={"branch_id": new_branch_id}, headers=headers
        )
    ).json()["data"]
    round_two = [node for node in after["nodes"] if node["round"] == 2]
    assert round_two, after["nodes"]
    assert any("山神庙" in node["content"] for node in round_two)

    branches = (
        await client.get(f"/api/v1/sessions/{session_id}/branches", headers=headers)
    ).json()["data"]
    assert next(item for item in branches if item["id"] == new_branch_id)["scene"] == "山神庙"
    assert next(item for item in branches if item["id"] == branch_id)["scene"] == "破庙"


async def test_command_intervention_is_private_to_target(client: AsyncClient):
    token, _, char_ids, session_id, branch_id = await _bootstrap(client, "m3_command")
    headers = _auth(token)

    resp = await client.post(
        f"/api/v1/sessions/{session_id}/intervene",
        json={
            "branch_id": branch_id,
            "mode": "command",
            "target_char_id": char_ids[0],
            "text": "试探白露，不要暴露身份",
        },
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    new_branch_id = resp.json()["data"]["new_branch_id"]

    tree = (
        await client.get(
            f"/api/v1/sessions/{session_id}/tree", params={"branch_id": new_branch_id}, headers=headers
        )
    ).json()["data"]
    intervention = tree["nodes"][-1]
    assert intervention["node_type"] == "intervention"
    assert intervention["visibility"] == "private"
    assert intervention["payload"]["target_char_id"] == char_ids[0]


async def test_fork_from_historical_node_and_rename(client: AsyncClient):
    token, _, _, session_id, branch_id = await _bootstrap(client, "m3_fork")
    headers = _auth(token)

    # 再推一轮，确保有跨轮节点
    await client.post(
        f"/api/v1/sessions/{session_id}/next_round",
        json={"branch_id": branch_id},
        headers=headers,
    )
    tree = (
        await client.get(f"/api/v1/sessions/{session_id}/tree", params={"branch_id": branch_id}, headers=headers)
    ).json()["data"]
    target = tree["nodes"][0]

    resp = await client.post(
        f"/api/v1/sessions/{session_id}/branches/{branch_id}/fork",
        json={"node_id": target["id"], "name": "回溯测试"},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    new_branch_id = resp.json()["data"]["new_branch_id"]

    forked = (
        await client.get(
            f"/api/v1/sessions/{session_id}/tree", params={"branch_id": new_branch_id}, headers=headers
        )
    ).json()["data"]
    assert len(forked["nodes"]) == 1
    assert forked["nodes"][0]["round"] == target["round"]
    assert forked["nodes"][0]["seq"] == target["seq"]

    # 原分支仍有完整两轮
    original = (
        await client.get(f"/api/v1/sessions/{session_id}/tree", params={"branch_id": branch_id}, headers=headers)
    ).json()["data"]
    assert len(original["nodes"]) == len(tree["nodes"])

    rename = await client.put(
        f"/api/v1/sessions/{session_id}/branches/{new_branch_id}",
        json={"name": "重命名分支"},
        headers=headers,
    )
    assert rename.status_code == 200
    assert rename.json()["data"]["name"] == "重命名分支"

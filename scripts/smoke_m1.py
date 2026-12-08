"""M1 全链路冒烟：注册 → 建项目 → 建角色 → 开会话 → 推 5 轮 → WS 收事件。

用法（先启动后端）：
    uv run python scripts/smoke_m1.py
"""

from __future__ import annotations

import asyncio
import json
import sys
import time

import httpx
import websockets

BASE = "http://127.0.0.1:8000"
API = f"{BASE}/api/v1"


async def _wait_round_end(ws, expected_round: int, timeout: float = 30) -> tuple[list[str], int]:
    types: list[str] = []
    lines = 0
    while True:
        raw = await asyncio.wait_for(ws.recv(), timeout=timeout)
        envelope = json.loads(raw)
        types.append(envelope["type"])
        if envelope["type"] == "line":
            lines += 1
        if envelope["type"] == "round_end" and envelope["data"]["round"] == expected_round:
            return types, lines


async def main() -> int:
    username = f"smoke_{int(time.time())}"
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{API}/auth/register",
            json={"username": username, "password": "smoke123"},
        )
        body = resp.json()
        if body["code"] != 0:
            print("注册失败", body)
            return 1
        headers = {"Authorization": f"Bearer {body['data']['access_token']}"}

        project = (
            await client.post(
                f"{API}/projects",
                json={"name": "冒烟项目", "description": "M1"},
                headers=headers,
            )
        ).json()["data"]

        char_ids = []
        for name, goal in [("沈砚", "查明真相"), ("白露", "护他周全")]:
            data = (
                await client.post(
                    f"{API}/characters",
                    json={
                        "project_id": project["id"],
                        "name": name,
                        "personality": "冷静",
                        "goal": goal,
                    },
                    headers=headers,
                )
            ).json()["data"]
            char_ids.append(data["id"])

        session = (
            await client.post(
                f"{API}/sessions",
                json={
                    "project_id": project["id"],
                    "name": "冒烟推演",
                    "mode": "manual",
                    "max_rounds": 5,
                    "initial_scene": "破庙",
                    "character_ids": char_ids,
                },
                headers=headers,
            )
        ).json()["data"]

        start = (
            await client.post(f"{API}/sessions/{session['id']}/start", headers=headers)
        ).json()["data"]
        branch_id = start["branch_id"]

        ws_url = (
            f"ws://127.0.0.1:8000/ws/story/{session['id']}"
            f"?branch_id={branch_id}&token={headers['Authorization'].split(' ', 1)[1]}"
        )
        event_types: list[str] = []
        lines = 0
        async with websockets.connect(ws_url) as ws:
            types, line_count = await _wait_round_end(ws, 1)
            event_types += types
            lines += line_count
            for round_no in range(2, 6):
                await client.post(
                    f"{API}/sessions/{session['id']}/next_round",
                    json={"branch_id": branch_id},
                    headers=headers,
                )
                types, line_count = await _wait_round_end(ws, round_no)
                event_types += types
                lines += line_count

        tree = (
            await client.get(f"{API}/sessions/{session['id']}/tree", headers=headers)
        ).json()["data"]
        rounds = sorted({node["round"] for node in tree["nodes"]})
        stats = (
            await client.get(f"{API}/sessions/{session['id']}/stats", headers=headers)
        ).json()["data"]

        print(f"WS 事件: {event_types[:8]} ... 共 {len(event_types)} 条，其中 line={lines}")
        print(f"落库轮次: {rounds}，节点数: {stats['nodes']}")
        ok = rounds == [1, 2, 3, 4, 5] and event_types.count("round_end") == 5 and lines > 0
        print("SMOKE " + ("PASS" if ok else "FAIL"))
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

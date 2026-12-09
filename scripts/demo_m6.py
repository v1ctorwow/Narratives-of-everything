"""M6 端到端演示：注册 → 建项目/角色/素材 → 推演 → 干预 → 导出 → 分享。

用法（先启动后端）：
    uv run python scripts/demo_m6.py
"""

from __future__ import annotations

import asyncio
import sys
import time

import httpx

BASE = "http://127.0.0.1:8000"
API = f"{BASE}/api/v1"

WORLD_TEXT = """# 北境设定

北境铁律：雪夜不得点燃红色灯笼，违者会被巡夜人带走。

势力：沈家掌刑律，白家掌药庐，裴氏行商往来各地。
"""


async def _wait_export(client: httpx.AsyncClient, session_id: int, headers: dict, task_id: int):
    for _ in range(40):
        tasks = (await client.get(f"{API}/sessions/{session_id}/exports", headers=headers)).json()["data"]
        task = next((item for item in tasks if item["id"] == task_id), None)
        if task and task["status"] in {"done", "failed"}:
            return task
        await asyncio.sleep(0.5)
    return None


async def _wait_rounds(
    client: httpx.AsyncClient,
    session_id: int,
    branch_id: int,
    headers: dict,
    target: int,
    timeout: float = 90,
) -> int:
    waited = 0.0
    current = 0
    while waited < timeout:
        tree = (
            await client.get(
                f"{API}/sessions/{session_id}/tree",
                params={"branch_id": branch_id},
                headers=headers,
            )
        ).json()["data"]
        current = max((node["round"] for node in tree["nodes"]), default=0)
        if current >= target:
            return current
        await asyncio.sleep(0.5)
        waited += 0.5
    raise RuntimeError(f"等待第 {target} 轮超时，当前第 {current} 轮")


async def main() -> int:
    username = f"demo_{int(time.time())}"
    async with httpx.AsyncClient(timeout=60) as client:
        register = await client.post(
            f"{API}/auth/register", json={"username": username, "password": "demo123456"}
        )
        token = register.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        project = (
            await client.post(
                f"{API}/projects",
                json={"name": "M6 演示项目", "description": "端到端演示"},
                headers=headers,
            )
        ).json()["data"]

        await client.post(
            f"{API}/materials",
            data={"project_id": str(project["id"]), "title": "北境设定", "category": "势力"},
            files={"file": ("world.md", WORLD_TEXT.encode("utf-8"), "text/markdown")},
            headers=headers,
        )

        char_ids = []
        for name, goal in [("沈砚", "查明旧案"), ("白露", "守住药庐"), ("裴无咎", "浑水摸鱼")]:
            data = (
                await client.post(
                    f"{API}/characters",
                    json={"project_id": project["id"], "name": name, "goal": goal},
                    headers=headers,
                )
            ).json()["data"]
            char_ids.append(data["id"])

        session = (
            await client.post(
                f"{API}/sessions",
                json={
                    "project_id": project["id"],
                    "name": "破庙夜话",
                    "mode": "manual",
                    "max_rounds": 20,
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
        await _wait_rounds(client, session["id"], branch_id, headers, 1)

        for target_round in (2, 3):
            await client.post(
                f"{API}/sessions/{session['id']}/next_round",
                json={"branch_id": branch_id},
                headers=headers,
            )
            await _wait_rounds(client, session["id"], branch_id, headers, target_round)

        intervene_body = (
            await client.post(
                f"{API}/sessions/{session['id']}/intervene",
                json={
                    "branch_id": branch_id,
                    "mode": "god",
                    "text": "场景改为「山神庙」，让两人避雨",
                },
                headers=headers,
            )
        ).json()
        if intervene_body["code"] != 0:
            raise RuntimeError(f"干预失败：{intervene_body['message']}")
        intervene = intervene_body["data"]
        await client.post(
            f"{API}/sessions/{session['id']}/next_round",
            json={"branch_id": intervene["new_branch_id"]},
            headers=headers,
        )
        await _wait_rounds(client, session["id"], intervene["new_branch_id"], headers, 4)

        export = (
            await client.post(
                f"{API}/sessions/{session['id']}/exports",
                json={"branch_id": intervene["new_branch_id"], "format": "md"},
                headers=headers,
            )
        ).json()["data"]
        export = await _wait_export(client, session["id"], headers, export["id"])

        share = (
            await client.post(
                f"{API}/projects/{project['id']}/share_links",
                json={"scope": "session", "target_id": session["id"], "expire_days": 7},
                headers=headers,
            )
        ).json()["data"]

        stats = (
            await client.get(
                f"{API}/sessions/{session['id']}/stats",
                params={"branch_id": intervene["new_branch_id"]},
                headers=headers,
            )
        ).json()["data"]

        download_url = export.get("download_url") if export else ""
        print(
            f"会话：{session['name']} (#{session['id']}) "
            f"分支：{branch_id} -> {intervene['new_branch_id']}"
        )
        print(f"统计：轮次 {stats['rounds']}，节点 {stats['nodes']}，分支 {stats['branches']}")
        print(f"导出：{export['status'] if export else 'timeout'} {download_url}")
        print(f"分享：{BASE.replace(':8000', ':5173')}{share['url']}")
        ok = bool(export and export["status"] == "done" and share.get("token"))
        print("DEMO " + ("PASS" if ok else "FAIL"))
        return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

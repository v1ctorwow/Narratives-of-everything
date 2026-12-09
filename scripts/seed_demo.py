"""准备演示数据：账号 webtest / webtest123，项目「浏览器验证项目」+ 3 个角色。

用法（先启动后端）：
    uv run python scripts/seed_demo.py
"""

from __future__ import annotations

import asyncio
import sys

import httpx

API = "http://127.0.0.1:8000/api/v1"

CHARACTERS = [
    {
        "name": "沈砚",
        "personality": "冷静克制，习惯先观察再出手。",
        "background": "北境旧族遗孤，背负灭门旧案。",
        "goal": "查清灭门真相，找到当年告密者。",
        "speech_style": "话少，句短。",
        "faction": "北境",
    },
    {
        "name": "白露",
        "personality": "外冷内热，对认定的人极重情义。",
        "background": "药庐传人，曾受沈家恩惠。",
        "goal": "护住沈砚，同时查明师父死因。",
        "speech_style": "语气直接，偶尔带刺。",
        "faction": "药庐",
    },
    {
        "name": "裴无咎",
        "personality": "圆滑缜密，擅长在各方之间周旋。",
        "background": "身份不明的行商，掌握多条暗线。",
        "goal": "把水搅浑，从中获利。",
        "speech_style": "爱用比喻，话里有话。",
        "faction": "中立",
    },
]

WORLD_TEXT = """# 北境设定

北境铁律：雪夜不得点燃红色灯笼，违者会被巡夜人带走。

势力分布：北境由三族共治，沈家掌刑律，白家掌药庐，裴氏行商往来各地。

地理：破庙位于北境旧道尽头，供桌后有一条通往后山的小径。

旧事：十年前沈家一夜覆灭，唯一留下的证据是一封带有香灰味的信。
"""


async def main() -> int:
    async with httpx.AsyncClient(timeout=20) as client:
        login = await client.post(
            f"{API}/auth/login", json={"username": "webtest", "password": "webtest123"}
        )
        if login.json()["code"] != 0:
            register = await client.post(
                f"{API}/auth/register",
                json={"username": "webtest", "password": "webtest123"},
            )
            if register.json()["code"] != 0:
                print("创建演示账号失败", register.text)
                return 1
            token = register.json()["data"]["access_token"]
        else:
            token = login.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        projects = (await client.get(f"{API}/projects", headers=headers)).json()["data"]
        project = next((p for p in projects if p["name"] == "浏览器验证项目"), None)
        if project is None:
            project = (
                await client.post(
                    f"{API}/projects",
                    json={"name": "浏览器验证项目", "description": "前端联调与演示"},
                    headers=headers,
                )
            ).json()["data"]

        existing = (
            await client.get(f"{API}/characters?project_id={project['id']}", headers=headers)
        ).json()["data"]
        names = {item["name"] for item in existing}
        for persona in CHARACTERS:
            if persona["name"] in names:
                continue
            await client.post(
                f"{API}/characters",
                json={"project_id": project["id"], **persona},
                headers=headers,
            )

        materials = (
            await client.get(f"{API}/materials?project_id={project['id']}", headers=headers)
        ).json()["data"]
        if not materials:
            await client.post(
                f"{API}/materials",
                data={
                    "project_id": str(project["id"]),
                    "title": "北境设定",
                    "category": "势力",
                },
                files={
                    "file": (
                        "beijing_setting.md",
                        WORLD_TEXT.encode("utf-8"),
                        "text/markdown",
                    )
                },
                headers=headers,
            )

        sessions = (
            await client.get(f"{API}/sessions?project_id={project['id']}", headers=headers)
        ).json()["data"]
        if not sessions:
            char_ids = [
                item["id"]
                for item in (
                    await client.get(
                        f"{API}/characters?project_id={project['id']}", headers=headers
                    )
                ).json()["data"]
            ]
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
            await client.post(f"{API}/sessions/{session['id']}/start", headers=headers)

        print(f"演示数据就绪：project_id={project['id']}，账号 webtest / webtest123")
        return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

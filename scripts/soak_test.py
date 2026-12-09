"""长时间稳定性 soak：持续推演 + 健康检查，用于 24h 验收。

用法：
    uv run python scripts/soak_test.py --minutes 60 --interval 2
    24 小时验收：uv run python scripts/soak_test.py --minutes 1440 --interval 5
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
import time

import httpx

BASE = "http://127.0.0.1:8000"
API = f"{BASE}/api/v1"


async def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--minutes", type=float, default=60)
    parser.add_argument("--interval", type=float, default=2)
    args = parser.parse_args()

    username = f"soak_{int(time.time())}"
    async with httpx.AsyncClient(timeout=60) as client:
        register = await client.post(
            f"{API}/auth/register", json={"username": username, "password": "soak123456"}
        )
        token = register.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        project = (
            await client.post(f"{API}/projects", json={"name": "Soak 项目"}, headers=headers)
        ).json()["data"]
        char_ids = []
        for name in ["沈砚", "白露"]:
            char_ids.append(
                (
                    await client.post(
                        f"{API}/characters",
                        json={"project_id": project["id"], "name": name, "goal": "推进剧情"},
                        headers=headers,
                    )
                ).json()["data"]["id"]
            )
        session = (
            await client.post(
                f"{API}/sessions",
                json={
                    "project_id": project["id"],
                    "name": "Soak 会话",
                    "mode": "manual",
                    "max_rounds": 100000,
                    "initial_scene": "长夜",
                    "character_ids": char_ids,
                },
                headers=headers,
            )
        ).json()["data"]
        branch_id = (
            await client.post(f"{API}/sessions/{session['id']}/start", headers=headers)
        ).json()["data"]["branch_id"]

        deadline = time.time() + args.minutes * 60
        latencies: list[float] = []
        failures = 0
        rounds = 0
        while time.time() < deadline:
            started = time.perf_counter()
            try:
                response = await client.post(
                    f"{API}/sessions/{session['id']}/next_round",
                    json={"branch_id": branch_id},
                    headers=headers,
                )
                if response.status_code >= 500:
                    failures += 1
                latencies.append(time.perf_counter() - started)
            except Exception:
                failures += 1
            rounds += 1
            if rounds % 20 == 0:
                health = await client.get(f"{BASE}/health")
                print(
                    f"round={rounds} health={health.status_code} "
                    f"p50={statistics.median(latencies):.3f}s failures={failures}"
                )
            await asyncio.sleep(args.interval)

        stats = (
            await client.get(
                f"{API}/sessions/{session['id']}/stats",
                params={"branch_id": branch_id},
                headers=headers,
            )
        ).json()["data"]
        print(
            f"SOAK 完成：请求 {rounds}，失败 {failures}，"
            f"P50 {statistics.median(latencies):.3f}s，落库轮次 {stats['rounds']}"
        )
        return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

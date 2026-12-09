"""准备第二组手动测试数据：项目「雾港纪事」+ 5 个角色 + 世界观设定。

与 seed_demo.py 的「浏览器验证项目」互不影响，便于测试 RAG 检索、干预派生分支、
角色面板与导出等功能。

用法（先启动后端，账号默认 webtest / webtest123）：
    uv run python scripts/seed_world_demo.py
"""

from __future__ import annotations

import asyncio
import sys
import time

import httpx

API = "http://127.0.0.1:8000/api/v1"
USERNAME = "webtest"
PASSWORD = "webtest123"
PROJECT_NAME = "雾港纪事"

CHARACTERS = [
    {
        "name": "顾栖潮",
        "personality": "冷静守序，习惯把情绪藏进公事公办的口吻里。",
        "background": "潮议会最年轻的巡港官，父亲死于十二年前的默灯之夜。",
        "goal": "暗中查明第七商团失踪的真相，同时保住巡港官的位置。",
        "speech_style": "像在念公文，克制、准确，爱用潮汐作比喻。",
        "faction": "潮议会",
    },
    {
        "name": "岑雾",
        "personality": "虔诚到偏执，能听见雾里的低语，也愿意为它赴死。",
        "background": "灰潮教的听雾人，在沉街地下祭所长大的孤儿。",
        "goal": "让熄灭百年的默灯重新燃起，证明雾神没有抛弃雾港。",
        "speech_style": "半句经文半句谵语，常把别人的话重复一遍再回答。",
        "faction": "灰潮教",
    },
    {
        "name": "阿鸢",
        "personality": "寡言、守诺，答应的事从不解释也不会反悔。",
        "background": "渡鸦邮会信使，怀里揣着一封不能拆的黑羽信。",
        "goal": "把黑羽信送到默灯塔顶的那个人手里，并且活到送完为止。",
        "speech_style": "极简，一次不超过两句，从不解释动机。",
        "faction": "渡鸦邮会",
    },
    {
        "name": "商叙",
        "personality": "圆滑、嗜酒，习惯用自嘲掩饰算计。",
        "background": "第七商团的旧账房，十二年前那晚唯一留在岸上的活口。",
        "goal": "用手里那本旧账本换一张离开雾港的船票。",
        "speech_style": "张嘴就是数目和人情，喜欢用买卖打比方。",
        "faction": "中立",
    },
    {
        "name": "潮生",
        "personality": "机灵、话多，好奇心压过恐惧。",
        "background": "沉街拾荒的少年，姐姐在大潮那晚失踪。",
        "goal": "找到姐姐，哪怕要跟着雾走进沉街最深处。",
        "speech_style": "孩子气，爱追问，说到姐姐时声音会突然低下去。",
        "faction": "沉街",
    },
]

WORLD_TEXT = """# 雾港世界观设定

## 一、地理

雾港建在环形礁脊上，城分三层：上城的灯塔台地、中城的市集与公署、下层的「沉街」。
每逢大潮，海水会漫过沉街，居民称之为「潮洗」。潮洗之后，沉街的巷道会改变走向，
只有本地拾荒者还记得旧路。

城中央矗立着熄灭百年的灯塔「默灯」，塔身由灰白色珊瑚石砌成，塔顶的灯室常年锁闭。
传说灯芯以深海鲸脂制成，点燃后能照见尚未发生的潮汐。

## 二、三大势力

- 潮议会：掌港口税权与航路执照，由七个商团轮流执掌，表面中立。
  巡港官是议会唯一持械的执法者，负责在大潮之夜封锁港口。
- 灰潮教：信奉「雾即神谕」，在沉街设地下祭所，掌握一种能让人短暂预见的「雾盐」。
  听雾人负责在雾中辨读神谕，地位仅次于教主。
- 渡鸦邮会：走私情报与信件的灰色组织，成员以黑色羽毛为记，
  从不失约，也从不留名；黑羽信是邮会最高凭证。

## 三、铁律与禁忌

1. 大潮之夜不得登上默灯，违者会被潮议会以「引雾者」之名放逐出港。
2. 沉街的雾盐不可带出港界，带出者三日内必定失踪。
3. 渡鸦邮会的信件一旦寄出，任何人不得拆阅，包括收信人本人。
4. 潮洗期间不得敲响上城的警钟，钟声会引来雾中的东西。

## 四、旧事：默灯之夜

十二年前的大潮夜，第七商团连同整支船队随潮水消失，默灯在那一夜熄灭。
官方记载是海难，但沉街的老人说，那晚有人听见灯塔里传出钟声，
而第七商团的旧账房商叙，是唯一留在岸上的活口。

## 五、关键物件

- 鲸脂灯芯：默灯的核心，据说能照见「未发生的潮汐」。
- 雾盐瓶：灰潮教圣物，掌心大小，内壁刻满潮汐刻度，摇动时有细响。
- 黑羽信：渡鸦邮会的最高凭证，可要求任何成员兑现一次承诺。
- 第七商团旧账本：记录着十二年前那批货物的真实去向与经手人。

## 六、当前局势

大潮将至，潮议会封锁港口并收缴民间船只；灰潮教在沉街连夜召集信徒，
声称默灯将在大潮之夜重燃；渡鸦邮会忽然停止接单，只放出一封没有收件人姓名的黑羽信。
三股力量的平衡，正悬在这封信送达之前。
"""


async def _login(client: httpx.AsyncClient) -> str:
    login = await client.post(
        f"{API}/auth/login", json={"username": USERNAME, "password": PASSWORD}
    )
    if login.json()["code"] == 0:
        return login.json()["data"]["access_token"]
    register = await client.post(
        f"{API}/auth/register", json={"username": USERNAME, "password": PASSWORD}
    )
    if register.json()["code"] != 0:
        raise SystemExit(f"创建演示账号失败：{register.text}")
    return register.json()["data"]["access_token"]


async def _wait_index(client: httpx.AsyncClient, headers: dict, project_id: int) -> list:
    for _ in range(60):
        history = (
            await client.get(
                f"{API}/projects/{project_id}/retrieval",
                params={"q": "默灯之夜的钟声", "top_k": 3},
                headers=headers,
            )
        ).json()["data"]["hits"]
        if history:
            return history
        await asyncio.sleep(1)
    return []


async def main() -> int:
    async with httpx.AsyncClient(timeout=30) as client:
        token = await _login(client)
        headers = {"Authorization": f"Bearer {token}"}

        projects = (await client.get(f"{API}/projects", headers=headers)).json()["data"]
        project = next((p for p in projects if p["name"] == PROJECT_NAME), None)
        if project is None:
            project = (
                await client.post(
                    f"{API}/projects",
                    json={
                        "name": PROJECT_NAME,
                        "description": "潮汐与迷雾笼罩的港口城邦，三方势力暗战（手动测试用）",
                    },
                    headers=headers,
                )
            ).json()["data"]
            print(f"新建项目 {PROJECT_NAME} id={project['id']}")
        else:
            print(f"复用已有项目 {PROJECT_NAME} id={project['id']}")

        existing = (
            await client.get(
                f"{API}/characters", params={"project_id": project["id"]}, headers=headers
            )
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
            print(f"新增角色 {persona['name']}（{persona['faction']}）")

        materials = (
            await client.get(
                f"{API}/materials", params={"project_id": project["id"]}, headers=headers
            )
        ).json()["data"]
        if not any(item["title"] == "雾港世界观" for item in materials):
            await client.post(
                f"{API}/materials",
                data={
                    "project_id": str(project["id"]),
                    "title": "雾港世界观",
                    "category": "世界观",
                },
                files={
                    "file": (
                        "fog_harbor_world.md",
                        WORLD_TEXT.encode("utf-8"),
                        "text/markdown",
                    )
                },
                headers=headers,
            )
            print("上传世界观素材：雾港世界观")

        hits = await _wait_index(client, headers, project["id"])
        if hits:
            print(f"索引就绪，检索命中 {len(hits)} 条，示例：{hits[0]['content'][:40]}...")
        else:
            print("索引未在 60 秒内就绪，请稍后在「世界观」面板点击重新索引")

        sessions = (
            await client.get(
                f"{API}/sessions", params={"project_id": project["id"]}, headers=headers
            )
        ).json()["data"]
        if not sessions:
            chars = (
                await client.get(
                    f"{API}/characters", params={"project_id": project["id"]}, headers=headers
                )
            ).json()["data"]
            session = (
                await client.post(
                    f"{API}/sessions",
                    json={
                        "project_id": project["id"],
                        "name": "默灯将燃",
                        "mode": "manual",
                        "max_rounds": 12,
                        "initial_scene": "雾港·沉街码头，大潮将至",
                        "character_ids": [item["id"] for item in chars],
                    },
                    headers=headers,
                )
            ).json()["data"]
            print(f"创建会话「默灯将燃」id={session['id']}（未启动，进入后可点开始）")

        print("-" * 48)
        print(f"就绪：账号 {USERNAME} / {PASSWORD}")
        print(f"项目：{PROJECT_NAME}（id={project['id']}）")
        print("建议测试顺序：检索自测 → 开始推演 → 上帝干预派生分支 → 角色面板 → 导出")
        return 0


if __name__ == "__main__":
    started = time.time()
    code = asyncio.run(main())
    print(f"耗时 {time.time() - started:.1f}s")
    sys.exit(code)

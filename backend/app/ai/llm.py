"""模型接入层：默认接云端 Qwen（DashScope OpenAI 兼容端点）；
未配置 DASHSCOPE_API_KEY 时降级为确定性 Fake 模型，保证无 GPU 环境也能跑通与测试。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any, Protocol

from app.ai.prompts import (
    ACT_SYSTEM,
    INTERVENE_SYSTEM,
    NARRATE_SYSTEM,
    PLAN_SYSTEM,
    SUMMARY_SYSTEM,
    build_act_prompt,
    build_narrate_prompt,
    build_plan_prompt,
)
from app.core.config import settings


class LLMProvider(Protocol):
    async def plan(self, ctx: dict[str, Any]) -> dict[str, Any]: ...

    async def act(self, ctx: dict[str, Any], character: dict[str, Any]) -> dict[str, Any]: ...

    async def narrate(self, ctx: dict[str, Any], lines: list[dict[str, Any]]) -> str: ...

    async def parse_intervention(self, text: str, scene: str) -> dict[str, Any]: ...

    async def summarize(self, character: dict[str, Any], lines: list[str]) -> str: ...


_SCENE_PATTERN = re.compile(
    r"(?:场景|地点)?(?:改为|换成|换到|切换到|切到|转移到|来到)[「“]?([^」”。，,；;]+)"
)


def heuristic_intervention(text: str) -> dict[str, Any]:
    match = _SCENE_PATTERN.search(text)
    if match:
        return {"kind": "scene", "scene": match.group(1).strip(), "instruction": text}
    return {"kind": "event", "scene": None, "instruction": text}


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?|```$", "", cleaned, flags=re.MULTILINE).strip()
    match = re.search(r"\{[\s\S]*\}", cleaned)
    if not match:
        raise ValueError("模型输出中未找到 JSON")
    return json.loads(match.group(0))


class FakeLLM:
    """确定性离线模型：用于本地开发、CI 与无 GPU 演示。"""

    model_name = "fake-narrative-model"

    async def plan(self, ctx: dict[str, Any]) -> dict[str, Any]:
        chars = ctx["characters"][: ctx.get("max_chars", 3)]
        turn_order = [c["id"] for c in chars]
        round_no = ctx["round"]
        scene = ctx.get("forced_scene") or ctx["scene"]
        goals = [
            f"试探{scene}中众人的立场",
            f"推动{scene}的紧张气氛",
            "让角色交换关键线索",
            "在一轮冲突后留出喘息",
        ]
        goal = goals[round_no % len(goals)]
        if ctx.get("intervention_instruction"):
            goal = f"执行用户干预：{ctx['intervention_instruction'][:40]}"
        return {
            "turn_order": turn_order,
            "scene": scene,
            "goal": goal,
            "should_end": round_no >= ctx.get("max_rounds", 50),
        }

    async def act(self, ctx: dict[str, Any], character: dict[str, Any]) -> dict[str, Any]:
        name = character["name"]
        others = [c for c in ctx.get("characters", []) if c["id"] != character["id"]]
        target = others[0] if others else None
        round_no = ctx.get("round", 1)
        goal = character.get("goal") or "查明真相"
        lines = [
            f"关于「{ctx.get('plan_goal', '眼前之事')}」，你怎么看？",
            "我有一种预感，事情不会像表面这么简单。",
            f"{goal}这件事，我不打算再等了。",
        ]
        index = (round_no + character["id"]) % len(lines)
        content = lines[index]
        world = (ctx.get("world_context") or "").strip()
        if world:
            lines_in_world = [line.strip() for line in world.splitlines() if line.strip()]
            snippet = next(
                (line for line in lines_in_world if not line.startswith("#")),
                lines_in_world[0],
            )[:60]
            content = f"{content}（按设定：{snippet}）"
        if target and index != 1:
            return {
                "act_type": "dialogue",
                "content": content,
                "target_char_id": target["id"],
                "visibility": "public",
            }
        return {
            "act_type": "action",
            "content": f"{name}缓步走向{ctx['scene']}深处，目光扫过四周。{content}",
            "target_char_id": None,
            "visibility": "public",
        }

    async def narrate(self, ctx: dict[str, Any], lines: list[dict[str, Any]]) -> str:
        scene = ctx["scene"]
        round_no = ctx["round"]
        mood = ["空气仿佛凝住了。", "远处传来低沉的响动。", "烛火晃了一下，没人说话。"]
        return f"{scene}的动静渐渐平息。{mood[round_no % len(mood)]}"

    async def parse_intervention(self, text: str, scene: str) -> dict[str, Any]:
        return heuristic_intervention(text)

    async def summarize(self, character: dict[str, Any], lines: list[str]) -> str:
        excerpt = "；".join(line.strip() for line in lines[-3:] if line.strip())[:100]
        goal = character.get("goal") or "查明真相"
        return f"{character['name']}近期的经历：{excerpt}。目前仍以「{goal}」为目标。"


class CloudQwenLLM:
    """云端 Qwen（DashScope OpenAI 兼容端点），也可指向任意 OpenAI 兼容服务。"""

    def __init__(self) -> None:
        from langchain_openai import ChatOpenAI

        self._plan_llm = ChatOpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            temperature=0.2,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
        self._act_llm = ChatOpenAI(
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
            model=settings.llm_model,
            temperature=settings.llm_temperature,
            timeout=settings.llm_timeout_seconds,
            max_retries=settings.llm_max_retries,
        )
        self.model_name = settings.llm_model

    async def _chat(self, llm, system: str, user: str) -> str:
        result = await llm.ainvoke([("system", system), ("human", user)])
        content = result.content
        return content if isinstance(content, str) else str(content)

    async def plan(self, ctx: dict[str, Any]) -> dict[str, Any]:
        text = await self._chat(self._plan_llm, PLAN_SYSTEM, build_plan_prompt(ctx))
        try:
            return _extract_json(text)
        except (ValueError, json.JSONDecodeError):
            # 宽松降级：默认按顺序让全部角色登场
            return {
                "turn_order": [c["id"] for c in ctx["characters"][: ctx.get("max_chars", 3)]],
                "scene": ctx["scene"],
                "goal": "继续推进剧情",
                "should_end": False,
            }

    async def act(self, ctx: dict[str, Any], character: dict[str, Any]) -> dict[str, Any]:
        system = ACT_SYSTEM.format(
            name=character["name"],
            personality=character.get("personality", ""),
            background=character.get("background", ""),
            goal=character.get("goal", ""),
            speech_style=character.get("speech_style", ""),
        )
        text = await self._chat(self._act_llm, system, build_act_prompt(ctx, character))
        try:
            data = _extract_json(text)
            data.setdefault("act_type", "action")
            data.setdefault("visibility", "public")
            data.setdefault("target_char_id", None)
            return data
        except (ValueError, json.JSONDecodeError):
            return {
                "act_type": "action",
                "content": text[:200],
                "target_char_id": None,
                "visibility": "public",
                "parse_fallback": True,
            }

    async def narrate(self, ctx: dict[str, Any], lines: list[dict[str, Any]]) -> str:
        text = await self._chat(
            self._plan_llm, NARRATE_SYSTEM, build_narrate_prompt(ctx, lines)
        )
        return text.strip() or "场面暂时恢复了平静。"

    async def parse_intervention(self, text: str, scene: str) -> dict[str, Any]:
        prompt = f"当前场景：{scene}\n用户干预：{text}\n请输出解析 JSON。"
        try:
            raw = await self._chat(self._plan_llm, INTERVENE_SYSTEM, prompt)
            data = _extract_json(raw)
            data.setdefault("instruction", text)
            data.setdefault("scene", None)
            data.setdefault("kind", "scene" if data.get("scene") else "event")
            return data
        except Exception:
            return heuristic_intervention(text)

    async def summarize(self, character: dict[str, Any], lines: list[str]) -> str:
        body = "\n".join(lines[-15:])
        prompt = (
            f"角色：{character['name']}\n人设：{character.get('personality', '')}\n"
            f"目标：{character.get('goal', '')}\n近期经历：\n{body}\n请输出长期记忆摘要。"
        )
        text = await self._chat(self._plan_llm, SUMMARY_SYSTEM, prompt)
        return text.strip() or f"{character['name']}继续追查眼前之事。"


@lru_cache
def get_llm() -> LLMProvider:
    if settings.llm_api_key:
        return CloudQwenLLM()
    return FakeLLM()


def using_fake_llm() -> bool:
    return not bool(settings.llm_api_key)


def llm_model_name() -> str:
    return getattr(get_llm(), "model_name", "unknown")

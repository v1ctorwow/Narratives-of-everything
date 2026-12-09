"""Prompt 组装与上下文预算（对应开发文档 6.6）。"""

from __future__ import annotations

from typing import Any

# 8K 上下文预算（token），超预算时按 长期记忆 → 世界观片段 → 早期剧情 顺序裁剪
BUDGET = {
    "persona": 400,
    "world": 1000,
    "memory": 400,
    "recent_lines": 2000,
    "plan": 300,
    "output": 900,
}

PLAN_SYSTEM = """你是「万象叙事」的导演 Agent，负责控制一轮剧情的节奏。
只输出 JSON，不要输出解释。字段：
{"turn_order": [角色id...], "scene": "当前场景", "goal": "本轮节奏目标", "should_end": false}
规则：turn_order 只能从给定角色中选择；should_end 仅当剧情已闭环时置 true。"""

ACT_SYSTEM = """你是角色「{name}」，请严格保持人设，不要跳出角色。
人物设定：{personality}
背景：{background}
目标：{goal}
语言风格：{speech_style}

只输出 JSON，字段：
{{"act_type": "dialogue|action|inner", "content": "你的发言或动作",
"target_char_id": null, "visibility": "public|private|inner"}}
要求：内容不超过 200 字；对话需符合身份与当场情境；不得描写自己看不到的信息。"""

NARRATE_SYSTEM = """你是旁白 Agent。用 1-2 句第三人称描写收束本轮，不要替角色发言，不要引入未发生的事件。"""

INTERVENE_SYSTEM = """你是「万象叙事」的导演干预解析器。
把用户的干预指令解析为 JSON，字段：
{"kind": "scene|event|setting", "scene": "新的场景名或 null", "instruction": "给导演的执行说明"}
只输出 JSON。只有用户明确要求更换场景时才填写 scene，其余情况 scene 为 null。"""

SUMMARY_SYSTEM = """你是角色记忆摘要器。把给定角色的近期经历压缩成一段第三人称长期记忆。
要求：保留关键事件、关系变化与未完成目标；120 字以内；只输出摘要正文。"""


def build_plan_prompt(ctx: dict[str, Any]) -> str:
    chars = "\n".join(
        f"- id={c['id']} 姓名={c['name']} 目标={c.get('goal', '')}" for c in ctx["characters"]
    )
    recent = "\n".join(ctx.get("recent_lines", [])[-10:])
    intervention = ""
    if ctx.get("intervention_instruction"):
        intervention = f"用户干预（必须优先执行）：{ctx['intervention_instruction']}\n"
    forced_scene = ""
    if ctx.get("forced_scene"):
        forced_scene = f"本轮场景必须切换为：{ctx['forced_scene']}\n"
    return (
        f"场景：{ctx['scene']}\n"
        f"已有角色：\n{chars}\n"
        f"最近剧情：\n{recent or '（无）'}\n"
        f"本轮最大登场人数：{ctx.get('max_chars', 3)}\n"
        f"当前轮次：{ctx['round']}，最大轮次：{ctx.get('max_rounds', 50)}\n"
        f"{forced_scene}{intervention}"
        "请给出本轮导演计划。"
    )


def build_act_prompt(ctx: dict[str, Any], character: dict[str, Any]) -> str:
    recent = "\n".join(ctx.get("recent_lines", [])[-12:])
    target_hint = ctx.get("target_hint") or ""
    reject_hint = ctx.get("reject_reason") or ""
    sections: list[str] = [
        f"当前场景：{ctx['scene']}",
        f"本轮导演目标：{ctx.get('plan_goal', '')}",
    ]
    if ctx.get("world_context"):
        sections.append(f"【世界观设定（必须遵守）】\n{ctx['world_context']}")
    if ctx.get("memory_context"):
        sections.append(f"【你的记忆】\n{ctx['memory_context']}")
    if ctx.get("history_context"):
        sections.append(f"【相关剧情】\n{ctx['history_context']}")
    sections.extend(
        [
            f"你可见的最近剧情：\n{recent or '（无）'}",
            target_hint,
            (
                f"上一次生成被驳回，原因：{reject_hint}"
                if reject_hint
                else ""
            ),
            f"可用角色：{ctx.get('visible_characters_text', '')}",
            "请以角色身份做出一次行动。",
        ]
    )
    return "\n".join(section for section in sections if section)


def build_narrate_prompt(ctx: dict[str, Any], lines: list[dict[str, Any]]) -> str:
    body = "\n".join(f"{line['speaker']}：{line['content']}" for line in lines)
    return f"场景：{ctx['scene']}\n本轮发生：\n{body}\n请写一段收束旁白。"

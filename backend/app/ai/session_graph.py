"""会话级编排图：加载快照 → 调用单轮子图 → 等待用户（人在回路）。

一个分支对应一个 thread_id（session_id:branch_id）；状态存 Checkpoint，
MySQL 仍是唯一真相源，Checkpoint 只服务“跑完这一轮”。
"""

from __future__ import annotations

import asyncio
from typing import Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.ai.round_graph import round_graph
from app.core import metrics
from app.db.base import async_session_factory
from app.db.models import StorySession
from app.repositories import story_repo
from app.services import memory_summary_service
from app.services.ws_manager import ws_manager


class SessionState(TypedDict, total=False):
    session_id: int
    branch_id: int
    project_id: int
    mode: str
    max_rounds: int
    round: int
    status: str
    last_summary: dict[str, Any]


async def ensure_ready(state: SessionState) -> dict[str, Any]:
    async with async_session_factory() as db:
        session = await db.get(StorySession, state["session_id"])
        if session is None:
            return {"status": "finished"}
        current_round = await story_repo.max_round(db, state["branch_id"])
        status = session.status
        if status == "finished" or current_round >= session.max_rounds:
            if status != "finished":
                session.status = "finished"
                await db.commit()
            return {"status": "finished", "round": current_round}
        return {
            "status": status,
            "round": current_round,
            "mode": session.mode,
            "max_rounds": session.max_rounds,
        }


async def run_round(state: SessionState) -> dict[str, Any]:
    next_round = state.get("round", 0) + 1
    async with async_session_factory() as db:
        session = await db.get(StorySession, state["session_id"])
        if session is None:
            return {"status": "finished"}
        settings = dict(session.settings or {})
        max_rounds = session.max_rounds
        project_id = session.project_id

    try:
        result = await round_graph.ainvoke(
            {
                "session_id": state["session_id"],
                "branch_id": state["branch_id"],
                "project_id": project_id,
                "round": next_round,
                "max_rounds": max_rounds,
                "settings": settings,
                "recent_lines": [],
            },
            config={"recursion_limit": 50},
        )
    except Exception:
        metrics.ROUNDS.labels("error").inc()
        raise
    metrics.ROUNDS.labels("ok").inc()
    committed = result.get("committed", [])
    should_end = bool(result.get("should_end"))
    summary = {
        "round": next_round,
        "nodes": len(committed) + (1 if result.get("narration") else 0),
        "should_end": should_end,
    }
    await ws_manager.publish(state["session_id"], state["branch_id"], "round_end", summary)
    await memory_summary_service.maybe_summarize(
        state["session_id"], state["branch_id"], next_round
    )
    # 自动模式给事件循环让出执行权，避免长循环饿死其他请求
    await asyncio.sleep(0)
    return {"round": next_round, "last_summary": summary}


async def wait_user(state: SessionState) -> dict[str, Any]:
    if state.get("mode") != "auto":
        decision = interrupt({"await": "user", "round": state.get("round", 0)})
        action = decision.get("action", "continue") if isinstance(decision, dict) else "continue"
        if action == "stop":
            async with async_session_factory() as db:
                session = await db.get(StorySession, state["session_id"])
                if session is not None and session.status != "finished":
                    session.status = "finished"
                    await db.commit()
            return {"status": "finished"}

    async with async_session_factory() as db:
        session = await db.get(StorySession, state["session_id"])
        status = session.status if session else "finished"
    return {"status": status}


def route_after_ready(state: SessionState) -> str:
    status = state.get("status")
    if status == "finished":
        return "end"
    if status == "paused":
        return "wait"
    return "run"


def route_after_wait(state: SessionState) -> str:
    return "end" if state.get("status") == "finished" else "again"


def build_session_graph():
    builder = StateGraph(SessionState)
    builder.add_node("ensure_ready", ensure_ready)
    builder.add_node("run_round", run_round)
    builder.add_node("wait_user", wait_user)

    builder.add_edge(START, "ensure_ready")
    builder.add_conditional_edges(
        "ensure_ready",
        route_after_ready,
        {"run": "run_round", "wait": "wait_user", "end": END},
    )
    builder.add_edge("run_round", "wait_user")
    builder.add_conditional_edges(
        "wait_user", route_after_wait, {"again": "ensure_ready", "end": END}
    )
    return builder.compile(checkpointer=InMemorySaver())


session_graph = build_session_graph()


def thread_config(session_id: int, branch_id: int) -> dict[str, Any]:
    return {
        "configurable": {"thread_id": f"{session_id}:{branch_id}"},
        "recursion_limit": 200,
    }

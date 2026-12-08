from __future__ import annotations

from typing import Any

from app.core.trace import trace_id_ctx


def ok(data: Any = None, message: str = "ok") -> dict[str, Any]:
    return {"code": 0, "message": message, "data": data, "trace_id": trace_id_ctx.get()}


def fail(code: int, message: str) -> dict[str, Any]:
    return {"code": code, "message": message, "data": None, "trace_id": trace_id_ctx.get()}

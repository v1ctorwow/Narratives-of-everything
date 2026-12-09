"""WebSocket 连接管理与事件广播。

MVP 为单进程内存实现；多实例部署时把 broadcast 换成 Redis Pub/Sub 即可，
事件信封与 seq 补发逻辑保持不变。
"""

from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque
from typing import Any

from fastapi import WebSocket

from app.core import metrics


class WSManager:
    def __init__(self) -> None:
        self._connections: dict[int, dict[str, WebSocket]] = defaultdict(dict)
        self._seq: dict[tuple[int, int], int] = defaultdict(int)
        self._history: dict[tuple[int, int], deque[dict[str, Any]]] = defaultdict(
            lambda: deque(maxlen=500)
        )

    async def connect(self, session_id: int, websocket: WebSocket) -> str:
        await websocket.accept()
        conn_id = uuid.uuid4().hex
        self._connections[session_id][conn_id] = websocket
        metrics.WS_CONNECTIONS.inc()
        return conn_id

    def disconnect(self, session_id: int, conn_id: str) -> None:
        if self._connections[session_id].pop(conn_id, None) is not None:
            metrics.WS_CONNECTIONS.dec()

    def replay(self, session_id: int, branch_id: int, last_seq: int) -> list[dict[str, Any]]:
        history = self._history.get((session_id, branch_id), ())
        return [event for event in history if event["seq"] > last_seq]

    async def publish(
        self,
        session_id: int,
        branch_id: int,
        event_type: str,
        data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        key = (session_id, branch_id)
        self._seq[key] += 1
        envelope = {
            "v": 1,
            "type": event_type,
            "seq": self._seq[key],
            "session_id": session_id,
            "branch_id": branch_id,
            "ts": int(time.time() * 1000),
            "data": data or {},
        }
        self._history[key].append(envelope)
        await self._broadcast(session_id, envelope)
        return envelope

    async def _broadcast(self, session_id: int, envelope: dict[str, Any]) -> None:
        dead: list[str] = []
        for conn_id, ws in list(self._connections.get(session_id, {}).items()):
            try:
                await ws.send_json(envelope)
            except Exception:  # 连接已断开
                dead.append(conn_id)
        for conn_id in dead:
            self.disconnect(session_id, conn_id)


ws_manager = WSManager()

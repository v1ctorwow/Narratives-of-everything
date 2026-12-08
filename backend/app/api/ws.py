from __future__ import annotations

import logging

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.errors import ApiError
from app.db.base import async_session_factory
from app.repositories import story_repo
from app.services import auth_service, project_service, story_service
from app.services.ws_manager import ws_manager

logger = logging.getLogger(__name__)
router = APIRouter(tags=["ws"])


async def _close(websocket: WebSocket, code: int, reason: str) -> None:
    await websocket.close(code=code, reason=reason)


@router.websocket("/ws/story/{session_id}")
async def story_ws(
    websocket: WebSocket,
    session_id: int,
    branch_id: int = Query(...),
    token: str = Query(...),
    last_seq: int = Query(default=0),
):
    try:
        async with async_session_factory() as db:
            user = await auth_service.get_user_from_token(db, token)
            session = await story_repo.get_session(db, session_id)
            if session is None:
                await _close(websocket, 4404, "会话不存在")
                return
            await project_service.ensure_access(db, user, session.project_id)
            branch = await story_repo.get_branch(db, branch_id)
            if branch is None or branch.session_id != session_id:
                await _close(websocket, 4404, "分支不存在")
                return
    except ApiError as exc:
        await _close(websocket, 4401 if exc.code in (10001, 10002) else 4403, exc.message)
        return

    conn_id = await ws_manager.connect(session_id, websocket)
    try:
        for event in ws_manager.replay(session_id, branch_id, last_seq):
            await websocket.send_json(event)

        while True:
            message = await websocket.receive_json()
            msg_type = message.get("type")
            if msg_type == "ping":
                await websocket.send_json(
                    {
                        "v": 1,
                        "type": "pong",
                        "seq": 0,
                        "session_id": session_id,
                        "branch_id": branch_id,
                        "ts": 0,
                        "data": {},
                    }
                )
            elif msg_type == "resume":
                async with async_session_factory() as db:
                    try:
                        await story_service.next_round(db, user, session_id, branch_id)
                    except ApiError as exc:
                        await websocket.send_json(
                            {
                                "v": 1,
                                "type": "error",
                                "seq": 0,
                                "session_id": session_id,
                                "branch_id": branch_id,
                                "ts": 0,
                                "data": {"code": exc.code, "message": exc.message},
                            }
                        )
            elif msg_type in {"pause", "stop"}:
                async with async_session_factory() as db:
                    try:
                        if msg_type == "pause":
                            await story_service.pause_session(db, user, session_id, branch_id)
                        else:
                            await story_service.stop_session(db, user, session_id, branch_id)
                    except ApiError as exc:
                        await websocket.send_json(
                            {
                                "v": 1,
                                "type": "error",
                                "seq": 0,
                                "session_id": session_id,
                                "branch_id": branch_id,
                                "ts": 0,
                                "data": {"code": exc.code, "message": exc.message},
                            }
                        )
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("WebSocket 异常 session=%s", session_id)
    finally:
        ws_manager.disconnect(session_id, conn_id)

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    auth,
    characters,
    exports,
    health,
    projects,
    sessions,
    share,
    world,
    ws,
)
from app.core import metrics
from app.core.config import settings
from app.core.errors import ApiError
from app.core.logging import configure_logging
from app.core.response import fail
from app.core.trace import trace_id_middleware
from app.db.base import init_db

configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 开发默认自动建表；生产以 Alembic 迁移为准
    if settings.env != "prod":
        await init_db()
    yield


app = FastAPI(title=f"{settings.app_name} API", version="0.1.0", lifespan=lifespan)
app.middleware("http")(trace_id_middleware)


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    route = request.scope.get("route")
    route_path = getattr(route, "path", request.url.path)
    metrics.HTTP_REQUESTS.labels(
        request.method, route_path, str(response.status_code)
    ).inc()
    metrics.HTTP_LATENCY.labels(request.method, route_path).observe(
        time.perf_counter() - started
    )
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(ApiError)
async def api_error_handler(request: Request, exc: ApiError):
    return JSONResponse(status_code=exc.http_status, content=fail(exc.code, exc.message))


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0] if exc.errors() else {}
    message = f"参数校验失败: {first.get('loc')} {first.get('msg')}"
    return JSONResponse(status_code=422, content=fail(20002, message))


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("未处理异常 path=%s", request.url.path)
    return JSONResponse(status_code=500, content=fail(50000, "内部错误"))


app.include_router(health.router)
app.include_router(auth.router, prefix=settings.api_prefix)
app.include_router(projects.router, prefix=settings.api_prefix)
app.include_router(characters.router, prefix=settings.api_prefix)
app.include_router(sessions.router, prefix=settings.api_prefix)
app.include_router(world.router, prefix=settings.api_prefix)
app.include_router(exports.router, prefix=settings.api_prefix)
app.include_router(share.router, prefix=settings.api_prefix)
app.include_router(ws.router)

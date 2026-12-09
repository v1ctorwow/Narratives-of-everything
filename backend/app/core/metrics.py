"""Prometheus 指标定义与导出。"""

from __future__ import annotations

from prometheus_client import (
    CONTENT_TYPE_LATEST,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)

HTTP_REQUESTS = Counter(
    "narratives_http_requests_total",
    "HTTP 请求数",
    ["method", "route", "status"],
)
HTTP_LATENCY = Histogram(
    "narratives_http_latency_seconds",
    "HTTP 请求耗时",
    ["method", "route"],
    buckets=(0.01, 0.05, 0.1, 0.3, 0.5, 1, 3, 5, 10, 30),
)
LLM_CALLS = Counter(
    "narratives_llm_calls_total",
    "模型调用次数",
    ["purpose", "status"],
)
LLM_LATENCY = Histogram(
    "narratives_llm_latency_seconds",
    "模型调用耗时",
    ["purpose"],
    buckets=(0.1, 0.3, 0.5, 1, 3, 5, 10, 20, 30, 60),
)
ROUNDS = Counter("narratives_rounds_total", "推演轮次结果", ["status"])
RETRIEVAL_LATENCY = Histogram(
    "narratives_retrieval_latency_seconds",
    "分层检索耗时",
    buckets=(0.005, 0.01, 0.05, 0.1, 0.3, 0.5, 1, 3),
)
WS_CONNECTIONS = Gauge("narratives_ws_connections", "当前 WebSocket 连接数")


def record_llm_call(purpose: str, status: str, latency_ms: int) -> None:
    LLM_CALLS.labels(purpose, status).inc()
    LLM_LATENCY.labels(purpose).observe(max(latency_ms, 0) / 1000)


def metrics_payload() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST

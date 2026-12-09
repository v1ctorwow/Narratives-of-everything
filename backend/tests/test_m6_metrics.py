from __future__ import annotations

from httpx import AsyncClient


async def test_metrics_endpoint_exposes_counters(client: AsyncClient):
    await client.get("/health")
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert "narratives_http_requests_total" in response.text
    assert "python_info" in response.text

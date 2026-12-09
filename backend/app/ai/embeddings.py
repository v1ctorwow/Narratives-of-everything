"""Embedding：本地确定性哈希向量 / 云端 Qwen（DashScope 兼容 embeddings）。"""

from __future__ import annotations

import hashlib
import math
import re
from functools import lru_cache
from typing import Protocol

import httpx

from app.core.config import settings

_TOKEN = re.compile(r"[\u4e00-\u9fff]|[A-Za-z0-9_]+")


class EmbeddingProvider(Protocol):
    dim: int

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class HashEmbedding:
    """离线可用：字符/词级特征哈希，带符号累加后归一化。

    它不是语义模型，但能提供稳定的词面相关性，保证无 Key 环境可演示检索链路。
    """

    def __init__(self, dim: int | None = None) -> None:
        self.dim = dim or settings.embedding_dim

    def _tokens(self, text: str) -> list[str]:
        raw = _TOKEN.findall(text.lower())
        features = list(raw)
        # 中文二元组，提升短查询命中率
        cjk = [token for token in raw if len(token) == 1 and _TOKEN.fullmatch(token)]
        for first, second in zip(cjk, cjk[1:], strict=False):
            features.append(first + second)
        return features

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dim
        for token in self._tokens(text):
            digest = hashlib.md5(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]


class CloudEmbedding:
    """DashScope OpenAI 兼容 embeddings 接口（也兼容其他 OpenAI 风格服务）。"""

    def __init__(self) -> None:
        self.dim = settings.embedding_dim
        self._url = f"{settings.llm_base_url.rstrip('/')}/embeddings"
        self._model = settings.embedding_model
        self._api_key = settings.llm_api_key

    async def embed(self, texts: list[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        async with httpx.AsyncClient(timeout=settings.llm_timeout_seconds) as client:
            for start in range(0, len(texts), 10):
                batch = texts[start : start + 10]
                response = await client.post(
                    self._url,
                    headers={"Authorization": f"Bearer {self._api_key}"},
                    json={"model": self._model, "input": batch},
                )
                response.raise_for_status()
                payload = response.json()
                vectors.extend(item["embedding"] for item in payload["data"])
        if vectors:
            self.dim = len(vectors[0])
        return vectors


@lru_cache
def get_embedder() -> EmbeddingProvider:
    if settings.embedding_mode == "hash" or not settings.llm_api_key:
        return HashEmbedding()
    return CloudEmbedding()


def embedding_backend_name() -> str:
    return type(get_embedder()).__name__

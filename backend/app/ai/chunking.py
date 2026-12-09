"""切片器：按标题/段落优先切分，200–500 token，重叠约 20%。"""

from __future__ import annotations

import re

from app.core.config import settings

_CJK = re.compile(r"[\u4e00-\u9fff]")
_WORD = re.compile(r"[A-Za-z0-9_]+")
_SENTENCE = re.compile(r"(?<=[。！？!?；;])\s*")


def estimate_tokens(text: str) -> int:
    """无外部依赖的近似 token 估算：1 汉字 ≈ 1 token，英文按词计。"""
    cjk = len(_CJK.findall(text))
    words = len(_WORD.findall(text))
    punctuation = len(re.findall(r"[，。！？、；：“”‘’（）《》]", text))
    return max(1, cjk + words + punctuation // 2)


def _split_long_unit(unit: str, max_tokens: int) -> list[str]:
    if estimate_tokens(unit) <= max_tokens:
        return [unit]
    sentences = [item.strip() for item in _SENTENCE.split(unit) if item.strip()]
    if len(sentences) <= 1:
        # 没有句读的长文本按固定字数硬切
        size = max(100, max_tokens)
        return [unit[i : i + size] for i in range(0, len(unit), size)]
    pieces: list[str] = []
    buffer = ""
    for sentence in sentences:
        candidate = buffer + sentence
        if buffer and estimate_tokens(candidate) > max_tokens:
            pieces.append(buffer)
            buffer = sentence
        else:
            buffer = candidate
    if buffer:
        pieces.append(buffer)
    return pieces


def _units(text: str, source_type: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if source_type == "md":
        # 标题单独成块，正文按空行分段
        raw_units = re.split(r"\n(?=#{1,6}\s)|\n\s*\n", normalized)
    else:
        raw_units = re.split(r"\n\s*\n", normalized)
    units = [unit.strip() for unit in raw_units if unit.strip()]
    expanded: list[str] = []
    for unit in units:
        expanded.extend(_split_long_unit(unit, settings.chunk_max_tokens))
    return expanded


def _tail_overlap(units: list[str], target_tokens: int) -> list[str]:
    tail: list[str] = []
    total = 0
    for unit in reversed(units):
        tokens = estimate_tokens(unit)
        if total + tokens > target_tokens:
            break
        tail.insert(0, unit)
        total += tokens
    return tail


def split_text(text: str, source_type: str = "txt") -> list[dict]:
    """返回 [{content, token_count}]，短文本也会保留为一个切片。"""
    max_tokens = settings.chunk_max_tokens
    overlap_tokens = int(max_tokens * settings.chunk_overlap_ratio)
    units = _units(text, source_type)
    if not units:
        return []

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0

    for unit in units:
        unit_tokens = estimate_tokens(unit)
        if current and current_tokens + unit_tokens > max_tokens:
            chunks.append("\n\n".join(current))
            current = _tail_overlap(current, overlap_tokens)
            current_tokens = sum(estimate_tokens(item) for item in current)
        current.append(unit)
        current_tokens += unit_tokens

    if current:
        chunks.append("\n\n".join(current))

    result: list[dict] = []
    for content in chunks:
        content = content.strip()
        if not content:
            continue
        result.append({"content": content, "token_count": estimate_tokens(content)})
    return result

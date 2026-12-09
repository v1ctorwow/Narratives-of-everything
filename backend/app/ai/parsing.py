"""素材文档解析：TXT / Markdown / PDF / DOCX。"""

from __future__ import annotations

from pathlib import Path


class ParseError(Exception):
    """解析失败，错误信息会写入 material.error_msg。"""


def _decode_text(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if text.strip():
            return text
    raise ParseError("编码无法识别或文件为空，请转换编码后重试")


def _parse_pdf(path: Path) -> str:
    try:
        import pymupdf as fitz
    except ImportError:  # 兼容旧版 PyMuPDF
        import fitz  # type: ignore[no-redef]

    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ParseError(f"PDF 打开失败：{exc}") from exc

    parts: list[str] = []
    for page in document:
        parts.append(page.get_text("text"))
    document.close()
    text = "\n".join(parts).strip()
    if not text:
        raise ParseError("PDF 没有文本层，可能是扫描件，需要 OCR")
    return text


def _parse_docx(path: Path) -> str:
    try:
        from docx import Document
    except ImportError as exc:
        raise ParseError("缺少 python-docx，无法解析 DOCX") from exc

    try:
        document = Document(path)
    except Exception as exc:
        raise ParseError(f"DOCX 打开失败：{exc}") from exc

    parts: list[str] = []
    for paragraph in document.paragraphs:
        if paragraph.text.strip():
            style = (paragraph.style.name or "").lower()
            prefix = "## " if "heading" in style else ""
            parts.append(prefix + paragraph.text.strip())
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    text = "\n\n".join(parts).strip()
    if not text:
        raise ParseError("DOCX 中没有可用段落，请另存为新文件后重试")
    return text


def parse_document(path: Path, source_type: str) -> str:
    if not path.exists():
        raise ParseError("文件不存在或已丢失")
    if source_type in {"txt", "md"}:
        return _decode_text(path.read_bytes())
    if source_type == "pdf":
        return _parse_pdf(path)
    if source_type == "docx":
        return _parse_docx(path)
    raise ParseError(f"不支持的素材类型：{source_type}")

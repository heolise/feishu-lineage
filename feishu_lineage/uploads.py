"""Local attachment storage and lightweight text extraction."""
from __future__ import annotations

import re
import uuid
from pathlib import Path

from fastapi import UploadFile

from . import paths

MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_TEXT_CHARS = 20000
BLOCKED_EXTENSIONS = {
    "svg",
    "exe",
    "bat",
    "cmd",
    "sh",
    "ps1",
    "js",
    "html",
    "htm",
}
TEXT_EXTENSIONS = {"txt", "md", "csv", "json", "log"}
IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "webp"}


class UploadError(Exception):
    pass


def _upload_dir() -> Path:
    root = paths.home() / "uploads"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_name(name: str) -> str:
    base = Path(name or "file").name
    return re.sub(r"[^\w.\- ()一-鿿]", "_", base)[:160] or "file"


def _extract_text(path: Path, suffix: str) -> tuple[str, int]:
    """Return (text capped at MAX_TEXT_CHARS, total extracted character count)."""
    try:
        if suffix in TEXT_EXTENSIONS:
            raw = path.read_text(encoding="utf-8", errors="replace")
            return raw[:MAX_TEXT_CHARS], len(raw)
        if suffix == "docx":
            import docx

            doc = docx.Document(str(path))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            full = "\n".join(parts)
            return full[:MAX_TEXT_CHARS], len(full)
        if suffix == "xlsx":
            import openpyxl

            workbook = openpyxl.load_workbook(
                str(path), read_only=True, data_only=True
            )
            parts: list[str] = []
            used = 0
            total = 0

            def add_line(line: str) -> None:
                nonlocal used, total
                total += len(line) + (1 if total else 0)
                if used < MAX_TEXT_CHARS:
                    parts.append(line)
                    used += len(line) + 1

            for sheet in workbook.worksheets:
                add_line(f"# {sheet.title}")
                for row in sheet.iter_rows(values_only=True):
                    if any(value is not None for value in row):
                        add_line(
                            " | ".join(
                                "" if value is None else str(value)
                                for value in row
                            )
                        )
            return "\n".join(parts)[:MAX_TEXT_CHARS], total
    except Exception:  # noqa: BLE001
        return "", 0
    return "", 0


def save_upload(upload: UploadFile) -> dict:
    name = _safe_name(upload.filename or "file")
    suffix = Path(name).suffix.lower().lstrip(".")
    if suffix in BLOCKED_EXTENSIONS:
        raise UploadError("不支持可执行文件或 SVG")
    data = upload.file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadError("单个附件不能超过 20MB")
    if not data:
        raise UploadError("附件为空")

    attachment_id = uuid.uuid4().hex
    path = _upload_dir() / f"{attachment_id}{('.' + suffix) if suffix else ''}"
    path.write_bytes(data)
    mime = upload.content_type or ""
    if mime.startswith("image/") or suffix in IMAGE_EXTENSIONS:
        kind = "image"
    else:
        kind = "file"
    text, total_chars = _extract_text(path, suffix)
    return {
        "id": attachment_id,
        "kind": kind,
        "name": name,
        "mime": mime,
        "size": len(data),
        "path": str(path),
        "text": text,
        "text_total_chars": total_chars,
        "text_truncated": len(text) < total_chars,
    }

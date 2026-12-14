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
DOC_EXTENSIONS = {"docx", "xlsx", "pptx"}


class UploadError(Exception):
    pass


def _upload_dir() -> Path:
    root = paths.home() / "uploads"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_name(name: str) -> str:
    base = Path(name or "file").name
    return re.sub(r"[^\w.\- ()一-鿿]", "_", base)[:160] or "file"


def _extract_text(path: Path, suffix: str) -> str:
    try:
        if suffix in TEXT_EXTENSIONS:
            return path.read_text(encoding="utf-8", errors="replace")[
                :MAX_TEXT_CHARS
            ]
        if suffix == "docx":
            import docx

            doc = docx.Document(str(path))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
            return "\n".join(parts)[:MAX_TEXT_CHARS]
        if suffix == "xlsx":
            import openpyxl

            workbook = openpyxl.load_workbook(
                str(path), read_only=True, data_only=True
            )
            parts = []
            for sheet in workbook.worksheets:
                parts.append(f"# {sheet.title}")
                for row in sheet.iter_rows(values_only=True):
                    if any(value is not None for value in row):
                        parts.append(
                            " | ".join("" if value is None else str(value) for value in row)
                        )
                    if sum(len(part) for part in parts) > MAX_TEXT_CHARS:
                        break
                if sum(len(part) for part in parts) > MAX_TEXT_CHARS:
                    break
            return "\n".join(parts)[:MAX_TEXT_CHARS]
    except Exception:  # noqa: BLE001
        return ""
    return ""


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
    text = _extract_text(path, suffix)
    return {
        "id": attachment_id,
        "kind": kind,
        "name": name,
        "mime": mime,
        "size": len(data),
        "path": str(path),
        "text": text,
    }

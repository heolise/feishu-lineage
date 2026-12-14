"""File-backed formula request queue shared by the web UI and MCP server.

Flow:
  UI creates a pending request with the user's prompt + selected fields.
  Any MCP agent reads it, generates the formula itself, and submits it.
  The UI polls the same file and renders the result.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import uuid
from pathlib import Path

from . import paths
from .validate import validate_formula


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _request_path(request_id: str) -> Path:
    safe = "".join(ch for ch in request_id if ch.isalnum() or ch in "-_")
    return paths.requests_dir() / f"{safe}.json"


def _write_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def create_request(
    context: dict,
    analysis_path: str | Path | None = None,
) -> dict:
    request_id = uuid.uuid4().hex
    resolved_analysis = (
        Path(analysis_path).expanduser()
        if analysis_path
        else paths.analysis_path()
    )
    request = {
        "id": request_id,
        "status": "pending",
        "created_at": _now(),
        "target": context.get("target"),
        "fields": context.get("fields"),
        "intent": context.get("intent"),
        "prompt": context.get("prompt"),
        "context": context,
        "analysis_path": str(resolved_analysis),
    }
    _write_atomic(_request_path(request_id), request)
    return request


def get_request(request_id: str) -> dict:
    path = _request_path(request_id)
    if not path.exists():
        raise FileNotFoundError(f"找不到公式请求：{request_id}")
    return _read(path)


def list_requests(status: str | None = None) -> list[dict]:
    items = []
    for path in paths.requests_dir().glob("*.json"):
        try:
            request = _read(path)
        except (OSError, json.JSONDecodeError):
            continue
        if status and request.get("status") != status:
            continue
        items.append(
            {
                "id": request.get("id"),
                "status": request.get("status"),
                "created_at": request.get("created_at"),
                "target": request.get("target"),
                "fields": request.get("fields"),
                "intent": request.get("intent"),
            }
        )
    return sorted(items, key=lambda item: item.get("created_at") or "", reverse=True)


def submit_formula(
    request_id: str,
    formula: str,
    explanation: str = "",
    assumptions: list[str] | None = None,
    warnings: list[str] | None = None,
    rule_summary: str = "",
    trials: list[dict] | None = None,
) -> dict:
    request = get_request(request_id)
    analysis_path = Path(
        request.get("analysis_path") or paths.analysis_path()
    ).expanduser()
    if not analysis_path.exists():
        return {
            "ok": False,
            "error": f"找不到分析数据：{analysis_path}",
            "status": request.get("status"),
        }

    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    target = request.get("target") or {}
    target_sheet = target.get("sheet") or ""
    target_column = target.get("column") or None
    formula = (formula or "").strip()
    errors, validation_warnings = validate_formula(
        analysis, target_sheet, formula, target_column
    )
    merged_warnings = list(
        dict.fromkeys([*(warnings or []), *validation_warnings])
    )

    if errors:
        request.update(
            {
                "status": "invalid",
                "formula": formula,
                "rule_summary": rule_summary.strip(),
                "explanation": explanation.strip(),
                "trials": trials or [],
                "assumptions": assumptions or [],
                "warnings": merged_warnings,
                "errors": errors,
                "submitted_at": _now(),
            }
        )
        _write_atomic(_request_path(request_id), request)
        return {
            "ok": False,
            "status": "invalid",
            "formula": formula,
            "rule_summary": rule_summary.strip(),
            "explanation": explanation.strip(),
            "trials": trials or [],
            "errors": errors,
            "warnings": merged_warnings,
        }

    request.update(
        {
            "status": "completed",
            "formula": formula,
            "rule_summary": rule_summary.strip(),
            "explanation": explanation.strip(),
            "trials": trials or [],
            "assumptions": assumptions or [],
            "warnings": merged_warnings,
            "errors": [],
            "submitted_at": _now(),
        }
    )
    _write_atomic(_request_path(request_id), request)
    return {
        "ok": True,
        "status": "completed",
        "id": request_id,
        "formula": formula,
        "rule_summary": rule_summary.strip(),
        "explanation": explanation.strip(),
        "trials": trials or [],
        "assumptions": assumptions or [],
        "warnings": merged_warnings,
    }

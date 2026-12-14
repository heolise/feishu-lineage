"""File-backed formula request queue shared by the web UI and MCP server.

Flow:
  UI creates a pending request with the user's prompt + selected fields.
  Any MCP agent reads it, generates the formula itself, and submits it.
  The UI polls the same file and renders the result.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import uuid
from pathlib import Path

from . import paths
from .validate import validate_formula


def _now() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _safe_id(value: str) -> str:
    return "".join(ch for ch in value if ch.isalnum() or ch in "-_")


def _request_path(request_id: str) -> Path:
    return paths.requests_dir() / f"{_safe_id(request_id)}.json"


def _context_path(context_id: str) -> Path:
    return paths.contexts_dir() / f"{_safe_id(context_id)}.json"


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
    # `prompt` already embeds target/schema/attachments; don't duplicate it
    # inside `context` on disk or in MCP responses.
    context_payload = {
        key: value for key, value in context.items() if key != "prompt"
    }
    request = {
        "id": request_id,
        "status": "pending",
        "created_at": _now(),
        "target": context.get("target"),
        "fields": context.get("fields"),
        "intent": context.get("intent"),
        "prompt": context.get("prompt"),
        "context": context_payload,
        "analysis_path": str(resolved_analysis),
    }
    _write_atomic(_request_path(request_id), request)
    return request


def lean_request(request: dict) -> dict:
    """Return the token-lean view of a request for agents.

    The prompt already contains schema/attachments; callers that need the
    structured `context` can read it from disk directly.
    """
    return {key: value for key, value in request.items() if key != "context"}


def get_request(request_id: str) -> dict:
    path = _request_path(request_id)
    if not path.exists():
        raise FileNotFoundError(f"找不到公式请求：{request_id}")
    return _read(path)


def shared_context_id(batch_context: dict) -> str:
    """Deterministic id so identical batches share one stored context."""
    payload = {
        "shared_prompt": batch_context.get("shared_prompt"),
        "fields": batch_context.get("fields"),
        "intent": batch_context.get("intent"),
        "sheets": batch_context.get("sheets"),
        "attachments": batch_context.get("attachments"),
        "analysis_path": batch_context.get("analysis_path"),
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def create_batch(batch_context: dict) -> dict:
    """Create N pending requests sharing one stored context."""
    context_id = shared_context_id(batch_context)
    shared = {
        "id": context_id,
        "created_at": _now(),
        "shared_prompt": batch_context.get("shared_prompt"),
        "fields": batch_context.get("fields"),
        "intent": batch_context.get("intent"),
        "sheets": batch_context.get("sheets"),
        "attachments": batch_context.get("attachments"),
        "analysis_path": batch_context.get("analysis_path"),
    }
    _write_atomic(_context_path(context_id), shared)

    batch_id = uuid.uuid4().hex
    created_at = _now()
    requests = []
    for item in batch_context.get("targets") or []:
        request_id = uuid.uuid4().hex
        request = {
            "id": request_id,
            "status": "pending",
            "created_at": created_at,
            "batch_id": batch_id,
            "context_id": context_id,
            "target": item.get("target"),
            "fields": batch_context.get("fields"),
            "intent": batch_context.get("intent"),
            "existing_patterns": item.get("existing_patterns") or [],
            "target_prompt": item.get("target_prompt") or "",
            "analysis_path": batch_context.get("analysis_path"),
        }
        _write_atomic(_request_path(request_id), request)
        requests.append(
            {
                "id": request_id,
                "status": "pending",
                "target": request["target"],
            }
        )
    return {
        "batch_id": batch_id,
        "context_id": context_id,
        "requests": requests,
    }


def get_public_request(request_id: str, include_context: bool = False) -> dict:
    """Resolve a request into the payload returned to agents/UI."""
    request = get_request(request_id)
    if not request.get("context_id"):
        result = dict(request)
        if not include_context:
            result.pop("context", None)
        return result

    shared_path = _context_path(request["context_id"])
    shared = _read(shared_path) if shared_path.exists() else {}
    result = {
        key: value
        for key, value in request.items()
        if key not in ("context", "target_prompt")
    }
    result["prompt"] = (
        (shared.get("shared_prompt") or "")
        + "\n\n"
        + (request.get("target_prompt") or "")
    )
    if include_context:
        result["context"] = {
            "target": request.get("target"),
            "fields": shared.get("fields") or request.get("fields"),
            "intent": shared.get("intent") or request.get("intent"),
            "sheets": shared.get("sheets") or [],
            "existing_patterns": request.get("existing_patterns") or [],
            "attachments": shared.get("attachments") or [],
            "analysis_path": shared.get("analysis_path")
            or request.get("analysis_path"),
        }
    return result


def get_batch(context_id: str) -> dict:
    """Return the shared prompt once plus per-target prompt deltas."""
    path = _context_path(context_id)
    if not path.exists():
        raise FileNotFoundError(f"找不到共享上下文：{context_id}")
    shared = _read(path)
    items = []
    for request_path in paths.requests_dir().glob("*.json"):
        try:
            request = _read(request_path)
        except (OSError, json.JSONDecodeError):
            continue
        if request.get("context_id") != context_id:
            continue
        items.append(
            {
                "id": request.get("id"),
                "status": request.get("status"),
                "target": request.get("target"),
                "target_prompt": request.get("target_prompt"),
                "created_at": request.get("created_at"),
            }
        )
    items.sort(key=lambda item: item.get("created_at") or "")
    return {
        "context_id": context_id,
        "shared_prompt": shared.get("shared_prompt"),
        "requests": items,
        "assemble": (
            "对每个请求：prompt = shared_prompt + '\\n\\n' + target_prompt；"
            "生成公式后调用 submit_formula(request_id, ...)。"
        ),
    }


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
                "context_id": request.get("context_id"),
                "batch_id": request.get("batch_id"),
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

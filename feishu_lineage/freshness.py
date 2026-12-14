"""Check whether a loaded analysis still matches the live spreadsheet.

Only sheet metadata and the header row are read, so the check is cheap and
never touches data cells. The UI uses it to warn before a stale analysis is
used to generate or write formulas.
"""
from __future__ import annotations

import datetime as _dt

from . import fetch

STALE_AFTER_SECONDS = 6 * 60 * 60
MAX_CHECK_COLUMNS = 100


def _now() -> _dt.datetime:
    return _dt.datetime.now().astimezone()


def _parse_time(value) -> _dt.datetime | None:
    if not value:
        return None
    try:
        parsed = _dt.datetime.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=_now().tzinfo)
    return parsed


def _letter_index(letter: str) -> int:
    value = 0
    for char in str(letter or "").upper():
        if "A" <= char <= "Z":
            value = value * 26 + (ord(char) - 64)
    return value


def _index_letter(index: int) -> str:
    value = max(1, int(index))
    out = ""
    while value > 0:
        value -= 1
        out = chr(65 + (value % 26)) + out
        value //= 26
    return out


def _normalized(value) -> str:
    return (value or "").strip()


def _empty_result(now: _dt.datetime, analysis: dict, error: str) -> dict:
    return {
        "ok": False,
        "generated_at": analysis.get("generated_at"),
        "age_seconds": _age_seconds(analysis, now),
        "stale": _is_stale(analysis, now),
        "stale_after_seconds": STALE_AFTER_SECONDS,
        "checked_at": now.isoformat(timespec="seconds"),
        "changed": False,
        "issues": [],
        "warnings": [],
        "error": error,
    }


def _age_seconds(analysis: dict, now: _dt.datetime) -> int | None:
    generated = _parse_time(analysis.get("generated_at"))
    if generated is None:
        return None
    return max(0, int((now - generated).total_seconds()))


def _is_stale(analysis: dict, now: _dt.datetime) -> bool:
    age = _age_seconds(analysis, now)
    return age is not None and age > STALE_AFTER_SECONDS


def _read_header(analysis: dict, sheet: dict, live: dict) -> list:
    token = (analysis.get("spreadsheet") or {}).get("token")
    sheet_id = live.get("sheet_id") or sheet.get("sheet_id")
    if not token or not sheet_id:
        raise RuntimeError("分析数据缺少 spreadsheet token 或 sheet_id")

    columns = [col for col in sheet.get("columns") or [] if col.get("letter")]
    last_used = max((_letter_index(col["letter"]) for col in columns), default=0)
    grid_columns = int(
        live.get("column_count") or sheet.get("column_count") or 0
    )
    last = max(last_used, min(grid_columns, MAX_CHECK_COLUMNS), 1)
    header_row = int(sheet.get("header_row") or 1)
    rng = f"A{header_row}:{_index_letter(last)}{header_row}"

    response = fetch.run_cli(
        [
            "sheets",
            "+read",
            "--spreadsheet-token",
            token,
            "--sheet-id",
            sheet_id,
            "--range",
            rng,
            "--as",
            "user",
            "--value-render-option",
            "UnformattedValue",
        ],
        timeout=120,
    )
    grid = fetch.extract_values(response)
    if not grid:
        return []
    row = grid[0]
    return row if isinstance(row, list) else []


def check(analysis: dict, now: _dt.datetime | None = None) -> dict:
    """Compare analyzed sheet titles/headers with the live spreadsheet."""
    now = now or _now()
    token = (analysis.get("spreadsheet") or {}).get("token")
    if not token:
        return _empty_result(now, analysis, "分析数据缺少 spreadsheet token")

    try:
        info = fetch.run_cli(
            [
                "sheets",
                "+info",
                "--spreadsheet-token",
                token,
                "--as",
                "user",
            ],
            timeout=120,
        )
        _title, live_sheets = fetch.parse_info(info)
    except Exception as exc:  # noqa: BLE001
        return _empty_result(now, analysis, str(exc))

    by_title = {sheet.get("title"): sheet for sheet in live_sheets}
    by_id = {
        sheet.get("sheet_id"): sheet
        for sheet in live_sheets
        if sheet.get("sheet_id")
    }

    issues: list[dict] = []
    warnings: list[str] = []

    for sheet in analysis.get("sheets") or []:
        title = sheet.get("title")
        live = by_title.get(title)
        if live is None:
            live = by_id.get(sheet.get("sheet_id"))
            if live is None:
                issues.append(
                    {
                        "sheet": title,
                        "kind": "missing_sheet",
                        "detail": f"表格中已找不到 sheet「{title}」",
                    }
                )
                continue
            issues.append(
                {
                    "sheet": title,
                    "kind": "sheet_renamed",
                    "detail": (
                        f"sheet「{title}」已改名为「{live.get('title')}」"
                    ),
                }
            )

        try:
            row = _read_header(analysis, sheet, live)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"{title}：读取表头失败（{exc}）")
            continue

        columns = [
            col for col in sheet.get("columns") or [] if col.get("letter")
        ]
        last_used = 0
        for col in columns:
            letter = str(col["letter"]).upper()
            index = _letter_index(letter) - 1
            last_used = max(last_used, index + 1)
            stored = _normalized(col.get("name"))
            current = _normalized(
                fetch.cell_text(row[index]) if 0 <= index < len(row) else ""
            )
            synthetic_empty = (
                col.get("role") == "empty" and stored == f"列{letter}"
            )
            if synthetic_empty:
                if current:
                    issues.append(
                        {
                            "sheet": title,
                            "kind": "header_added",
                            "detail": f"{letter} 列新增标题「{current}」",
                        }
                    )
                continue
            if stored and not current:
                issues.append(
                    {
                        "sheet": title,
                        "kind": "header_removed",
                        "detail": (
                            f"{letter} 列标题「{stored}」已被删除或清空"
                        ),
                    }
                )
            elif current and not stored:
                issues.append(
                    {
                        "sheet": title,
                        "kind": "header_added",
                        "detail": f"{letter} 列新增标题「{current}」",
                    }
                )
            elif stored and current and stored != current:
                issues.append(
                    {
                        "sheet": title,
                        "kind": "header_changed",
                        "detail": (
                            f"{letter} 列标题「{stored}」已变为「{current}」"
                        ),
                    }
                )

        for index in range(last_used, len(row)):
            current = _normalized(fetch.cell_text(row[index]))
            if current:
                issues.append(
                    {
                        "sheet": title,
                        "kind": "header_added",
                        "detail": (
                            f"{_index_letter(index + 1)} 列新增标题「{current}」"
                        ),
                    }
                )

    return {
        "ok": True,
        "generated_at": analysis.get("generated_at"),
        "age_seconds": _age_seconds(analysis, now),
        "stale": _is_stale(analysis, now),
        "stale_after_seconds": STALE_AFTER_SECONDS,
        "checked_at": now.isoformat(timespec="seconds"),
        "changed": bool(issues),
        "issues": issues,
        "warnings": warnings,
        "error": None,
    }

"""Safe, preview-first formula write-back.

The agent never gets a write tool. The UI creates a write plan, the user
confirms it, and only then is the exact target range written.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import hmac
import json
import re
import secrets
import time
from pathlib import Path

from . import fetch, paths, preview
from .validate import TARGET_COLUMN_RE, validate_formula

MAX_WRITE_ROWS = 5000
PLAN_TTL_SECONDS = 24 * 60 * 60
CELL_RE = re.compile(
    r"(?<![A-Za-z0-9_$'])(\$?[A-Za-z]{1,3})(\$?)(\d+)(?![A-Za-z0-9_(!'])"
)


class WriteError(Exception):
    pass


def _now_iso() -> str:
    return _dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _sheet(analysis: dict, title: str) -> dict:
    for sheet in analysis.get("sheets") or []:
        if sheet.get("title") == title:
            return sheet
    raise WriteError(f"找不到 sheet：{title}")


def _role(sheet: dict, column: str) -> str:
    wanted = column.upper()
    for col in sheet.get("columns") or []:
        if str(col.get("letter") or "").upper() == wanted:
            return col.get("role") or "empty"
    return "new"


def _read_range(analysis: dict, sheet: dict, rng: str) -> list[dict]:
    token = (analysis.get("spreadsheet") or {}).get("token")
    sheet_id = sheet.get("sheet_id")
    if not token or not sheet_id:
        raise WriteError("分析数据缺少 spreadsheet token 或 sheet_id")

    common = [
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
    ]
    fresp = fetch.run_cli([*common, "Formula"], timeout=120)
    vresp = fetch.run_cli([*common, "UnformattedValue"], timeout=120)
    fgrid = fetch.extract_values(fresp)
    vgrid = fetch.extract_values(vresp)

    out: list[dict] = []
    for index in range(max(len(fgrid), len(vgrid))):
        fcell = fgrid[index][0] if index < len(fgrid) and fgrid[index] else None
        vcell = vgrid[index][0] if index < len(vgrid) and vgrid[index] else None
        ft = fetch.cell_text(fcell)
        vt = fetch.cell_text(vcell)
        formula = ft if ft.startswith("=") else ""
        value = vt or ("" if formula else ft)
        out.append({"formula": formula, "value": value})
    return out


def check_target(analysis: dict, target: dict) -> dict:
    """Check header/source safety before the UI shows row inputs."""
    sheet_title = (target or {}).get("sheet")
    column = str((target or {}).get("column") or "").strip().upper()
    if not sheet_title:
        raise WriteError("缺少目标 sheet")
    if not TARGET_COLUMN_RE.fullmatch(column):
        raise WriteError("目标列格式不合法（应为 A、H、AA 这类列字母）")

    sheet = _sheet(analysis, sheet_title)
    header_row = int(sheet.get("header_row") or 1)
    row_count = int(sheet.get("row_count") or 0)
    header_values = _read_range(analysis, sheet, f"{column}{header_row}")
    header_cell = (
        header_values[0] if header_values else {"formula": "", "value": ""}
    )
    header = (header_cell.get("value") or header_cell.get("formula") or "").strip()
    role = _role(sheet, column)

    needs_header = not header
    data_start, data_end = preview.data_range(analysis, sheet_title)
    result = {
        "ok": True,
        "can_write": True,
        "needs_header": needs_header,
        "sheet": sheet_title,
        "column": column,
        "header": header,
        "header_row": header_row,
        "role": role,
        "row_count": row_count,
        "data_start_row": data_start,
        "data_end_row": data_end,
        "error": None,
    }
    if role == "formula":
        result.update(
            can_write=False,
            error="MVP 只允许写入新列/空列，已有公式列暂不支持",
        )
    elif role in {"source", "mixed"}:
        result.update(
            can_write=False,
            error="目标列包含人工数据，禁止写入",
        )
    return result


def shift_formula(formula: str, from_row: int, to_row: int) -> str:
    """Shift relative row references when filling a formula down."""
    offset = int(to_row) - int(from_row)
    if offset == 0:
        return formula

    def shift_segment(segment: str) -> str:
        def repl(match: re.Match[str]) -> str:
            col, dollar_row, row = match.group(1), match.group(2), match.group(3)
            if dollar_row:
                return match.group(0)
            return f"{col}{int(row) + offset}"

        return CELL_RE.sub(repl, segment)

    parts = re.split(r'("(?:[^"]|"")*")', formula)
    return "".join(
        part if part.startswith('"') else shift_segment(part)
        for part in parts
    )


def _plan_path(plan_id: str) -> Path:
    root = paths.home() / "write_plans"
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{plan_id}.json"


def _secret() -> str:
    path = paths.home() / "write_secret"
    if not path.exists():
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip()


def _plan_token(plan: dict) -> str:
    canonical = {
        "id": plan.get("id"),
        "expires_at": plan.get("expires_at"),
        "target": plan.get("target"),
        "needs_header": plan.get("needs_header"),
        "old_header": plan.get("old_header"),
        "header_row": plan.get("header_row"),
        "role": plan.get("role"),
        "formula_row": plan.get("formula_row"),
        "start_row": plan.get("start_row"),
        "end_row": plan.get("end_row"),
        "formula_template": plan.get("formula_template"),
        "cells": plan.get("cells") or [],
    }
    digest = hashlib.sha256(
        json.dumps(canonical, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    payload = f"{plan['id']}|{plan['expires_at']}|{digest}"
    return hmac.new(
        _secret().encode("utf-8"), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()


def _write_range(analysis: dict, sheet: dict, rng: str, values: list) -> dict:
    token = (analysis.get("spreadsheet") or {}).get("token")
    sheet_id = sheet.get("sheet_id")
    if not token or not sheet_id:
        raise WriteError("分析数据缺少 spreadsheet token 或 sheet_id")
    return fetch.run_cli(
        [
            "sheets",
            "+write",
            "--spreadsheet-token",
            token,
            "--sheet-id",
            sheet_id,
            "--range",
            rng,
            "--as",
            "user",
            "--values",
            json.dumps(values, ensure_ascii=False),
        ],
        timeout=180,
    )


def _audit(entry: dict) -> None:
    path = paths.home() / "write_audit.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def build_plan(
    analysis: dict,
    target: dict,
    formula: str,
    formula_row: int,
    start_row: int,
    end_row: int,
    header: str | None = None,
) -> dict:
    check = check_target(analysis, target)
    if not check["can_write"]:
        raise WriteError(check.get("error") or "目标列不可写入")

    new_header = (header or "").strip()
    if check["needs_header"] and not new_header:
        raise WriteError("请填写新列表头")
    if not check["needs_header"]:
        new_header = check["header"]
    if len(new_header) > 200:
        raise WriteError("表头不能超过 200 个字符")

    formula = (formula or "").strip()
    if not formula.startswith("="):
        raise WriteError("公式必须以 = 开头")
    formula_row = int(formula_row)
    start_row = int(start_row)
    end_row = int(end_row)
    if start_row <= check["header_row"]:
        raise WriteError("起始行必须大于表头行")
    if end_row < start_row:
        raise WriteError("结束行不能小于起始行")
    if check["row_count"] and end_row > check["row_count"]:
        raise WriteError(
            f"结束行超出数据范围：最大 {check['row_count']} 行"
        )
    if end_row - start_row + 1 > MAX_WRITE_ROWS:
        raise WriteError(f"一次最多写入 {MAX_WRITE_ROWS} 行")

    sheet = _sheet(analysis, target["sheet"])
    column = check["column"]
    errors, template_warnings = validate_formula(
        analysis, target["sheet"], formula, column
    )
    if errors:
        raise WriteError("；".join(errors))

    rows = list(range(start_row, end_row + 1))
    new_formulas = [
        shift_formula(formula, formula_row, row) for row in rows
    ]
    unique_formulas = list(dict.fromkeys(new_formulas))
    for candidate in unique_formulas:
        errors, _ = validate_formula(
            analysis, target["sheet"], candidate, column
        )
        if errors:
            raise WriteError(
                f"第 {rows[new_formulas.index(candidate)]} 行公式无效："
                + "；".join(errors)
            )

    rng = f"{column}{start_row}:{column}{end_row}"
    old_cells = _read_range(analysis, sheet, rng)
    if len(old_cells) < len(rows):
        old_cells += [{"formula": "", "value": ""}] * (
            len(rows) - len(old_cells)
        )

    cells = []
    warnings = list(template_warnings)
    overwritten = 0
    manual_values = 0
    for row, new_formula, old in zip(rows, new_formulas, old_cells):
        if old.get("formula") or old.get("value"):
            overwritten += 1
        if old.get("value") and not old.get("formula"):
            manual_values += 1
        cells.append(
            {
                "row": row,
                "old_formula": old.get("formula") or "",
                "old_value": old.get("value") or "",
                "new_formula": new_formula,
            }
        )

    if overwritten:
        warnings.append(f"目标范围有 {overwritten} 个非空单元格将被覆盖")
    if manual_values:
        warnings.append(f"目标范围包含 {manual_values} 个手工值，将被覆盖")
    if check["needs_header"]:
        warnings.append(
            f"将在第 {check['header_row']} 行创建表头：{new_header}"
        )

    plan_id = secrets.token_urlsafe(18)
    expires_at = int(time.time()) + PLAN_TTL_SECONDS
    plan = {
        "id": plan_id,
        "created_at": _now_iso(),
        "expires_at": expires_at,
        "target": {
            "sheet": target["sheet"],
            "column": column,
            "header": new_header,
        },
        "needs_header": check["needs_header"],
        "old_header": check["header"],
        "header_row": check["header_row"],
        "role": check["role"],
        "formula_row": formula_row,
        "start_row": start_row,
        "end_row": end_row,
        "formula_template": formula,
        "cells": cells,
        "warnings": list(dict.fromkeys(warnings)),
    }
    token = _plan_token(plan)
    _plan_path(plan_id).write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _audit(
        {
            "event": "plan",
            "at": plan["created_at"],
            "plan_id": plan_id,
            "sheet": target["sheet"],
            "column": column,
            "start_row": start_row,
            "end_row": end_row,
            "count": len(cells),
            "role": check["role"],
        }
    )

    sample_cells = (
        cells if len(cells) <= 10 else cells[:5] + cells[-5:]
    )
    return {
        "ok": True,
        "plan_id": plan_id,
        "token": token,
        "expires_at": expires_at,
        "target": plan["target"],
        "range": {
            "start_row": start_row,
            "end_row": end_row,
            "count": len(cells),
        },
        "header_row": check["header_row"],
        "needs_header": check["needs_header"],
        "role": check["role"],
        "formula_row": formula_row,
        "formula_template": formula,
        "samples": sample_cells,
        "warnings": plan["warnings"],
    }


def apply_plan(
    plan_id: str,
    token: str,
    confirmed: bool,
    confirmation: str = "",
) -> dict:
    if not confirmed:
        raise WriteError("必须先由用户确认写入")
    path = _plan_path(plan_id)
    if not path.exists():
        raise WriteError("写入计划不存在或已过期")
    plan = json.loads(path.read_text(encoding="utf-8"))
    if int(plan.get("expires_at") or 0) < int(time.time()):
        raise WriteError("写入计划已过期，请重新预览")
    if not hmac.compare_digest(_plan_token(plan), token or ""):
        raise WriteError("写入计划校验失败")

    expected_confirm = (
        f"{plan['target']['sheet']}!{plan['target']['column']}"
    )
    if (confirmation or "").strip() != expected_confirm:
        raise WriteError(f"确认文本不正确，请输入 {expected_confirm}")

    analysis_path = paths.analysis_path()
    if not analysis_path.exists():
        raise WriteError("找不到分析数据")
    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    check = check_target(analysis, plan["target"])
    if not check["can_write"]:
        raise WriteError(check.get("error") or "目标列不可写入")

    needs_header = bool(plan.get("needs_header"))
    if needs_header and check["header"]:
        raise WriteError("表头已被修改，请重新预览")
    if not needs_header and check["header"] != plan.get("old_header"):
        raise WriteError("表头已变化，请重新预览")

    sheet = _sheet(analysis, plan["target"]["sheet"])
    column = plan["target"]["column"]
    start_row = plan["start_row"]
    end_row = plan["end_row"]
    rng = f"{column}{start_row}:{column}{end_row}"
    header_range = f"{column}{plan['header_row']}"
    cells = plan["cells"]

    values = [
        [{"type": "formula", "text": cell["new_formula"]}] for cell in cells
    ]
    result: dict = {
        "ok": False,
        "plan_id": plan_id,
        "target": plan["target"],
        "range": rng,
        "count": len(cells),
        "rolled_back": False,
        "formula_row": plan["formula_row"],
        "header_created": False,
    }
    try:
        if needs_header:
            _write_range(
                analysis,
                sheet,
                header_range,
                [[plan["target"]["header"]]],
            )
            result["header_created"] = True

        _write_range(analysis, sheet, rng, values)
        readback = _read_range(analysis, sheet, rng)
        mismatches = []
        for index, cell in enumerate(cells):
            actual = (
                readback[index]["formula"]
                if index < len(readback)
                else ""
            )
            if actual.strip() != cell["new_formula"].strip():
                mismatches.append(
                    {
                        "row": cell["row"],
                        "expected": cell["new_formula"],
                        "actual": actual,
                    }
                )
        if mismatches:
            raise WriteError(
                f"写入后回读校验失败（{len(mismatches)} 行不一致）"
            )

        if needs_header:
            header_cells = _read_range(analysis, sheet, header_range)
            actual_header = (
                header_cells[0]["value"] if header_cells else ""
            )
            if actual_header.strip() != plan["target"]["header"]:
                raise WriteError("表头写入回读校验失败")

        result.update(ok=True, readback_ok=True, mismatches=[])
        plan["applied_at"] = _now_iso()
        plan["applied"] = True
        _plan_path(plan_id).write_text(
            json.dumps(plan, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        _audit(
            {
                "event": "apply",
                "at": _now_iso(),
                "plan_id": plan_id,
                "sheet": plan["target"]["sheet"],
                "column": column,
                "range": rng,
                "count": len(cells),
                "header_created": needs_header,
                "ok": True,
            }
        )
        return result
    except Exception as exc:  # noqa: BLE001
        rollback = _restore(
            analysis,
            sheet,
            rng,
            cells,
            header_range if needs_header else None,
            plan.get("old_header") or "",
        )
        result.update(
            error=str(exc),
            rolled_back=rollback,
            mismatches=locals().get("mismatches", []),
        )
        _audit(
            {
                "event": "apply_failed",
                "at": _now_iso(),
                "plan_id": plan_id,
                "sheet": plan["target"]["sheet"],
                "column": column,
                "range": rng,
                "count": len(cells),
                "error": str(exc),
                "rolled_back": rollback,
            }
        )
        return result


def _verified_plan(plan_id: str, token: str) -> dict:
    path = _plan_path(plan_id)
    if not path.exists():
        raise WriteError("写入计划不存在或已过期")
    plan = json.loads(path.read_text(encoding="utf-8"))
    if int(plan.get("expires_at") or 0) < int(time.time()):
        raise WriteError("写入计划已过期")
    if not hmac.compare_digest(_plan_token(plan), token or ""):
        raise WriteError("写入计划校验失败")
    return plan


def get_backup(plan_id: str, token: str) -> dict:
    plan = _verified_plan(plan_id, token)
    return {
        "ok": True,
        "plan_id": plan_id,
        "target": plan.get("target"),
        "header_row": plan.get("header_row"),
        "needs_header": plan.get("needs_header"),
        "old_header": plan.get("old_header"),
        "cells": plan.get("cells") or [],
        "applied_at": plan.get("applied_at"),
    }


def undo_plan(plan_id: str, token: str, confirmed: bool = True) -> dict:
    if not confirmed:
        raise WriteError("撤销需要用户确认")
    plan = _verified_plan(plan_id, token)
    if not plan.get("applied"):
        raise WriteError("这次写入还没有成功记录，无法撤销")
    if plan.get("undone_at"):
        raise WriteError("这次写入已经撤销过了")

    analysis_path = paths.analysis_path()
    if not analysis_path.exists():
        raise WriteError("找不到分析数据")
    analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
    sheet = _sheet(analysis, plan["target"]["sheet"])
    column = plan["target"]["column"]
    start_row = plan["start_row"]
    end_row = plan["end_row"]
    rng = f"{column}{start_row}:{column}{end_row}"
    header_range = f"{column}{plan['header_row']}"
    cells = plan["cells"]
    needs_header = bool(plan.get("needs_header"))

    restored = _restore(
        analysis,
        sheet,
        rng,
        cells,
        header_range if needs_header else None,
        plan.get("old_header") or "",
    )
    readback = _read_range(analysis, sheet, rng)
    mismatches = []
    for index, cell in enumerate(cells):
        actual = readback[index] if index < len(readback) else {
            "formula": "",
            "value": "",
        }
        expected_formula = cell.get("old_formula") or ""
        if expected_formula and actual.get("formula", "").strip() != expected_formula.strip():
            mismatches.append(
                {
                    "row": cell["row"],
                    "expected": expected_formula,
                    "actual": actual.get("formula", ""),
                }
            )
    if needs_header:
        header_cells = _read_range(analysis, sheet, header_range)
        actual_header = header_cells[0]["value"] if header_cells else ""
        if actual_header.strip() != (plan.get("old_header") or ""):
            mismatches.append(
                {
                    "row": plan["header_row"],
                    "expected": plan.get("old_header") or "",
                    "actual": actual_header,
                }
            )

    if mismatches:
        _audit(
            {
                "event": "undo_failed",
                "at": _now_iso(),
                "plan_id": plan_id,
                "sheet": plan["target"]["sheet"],
                "column": column,
                "range": rng,
                "mismatches": len(mismatches),
            }
        )
        return {
            "ok": False,
            "plan_id": plan_id,
            "restored": restored,
            "mismatches": mismatches,
            "error": "撤销回读校验失败",
        }

    plan["undone_at"] = _now_iso()
    _plan_path(plan_id).write_text(
        json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _audit(
        {
            "event": "undo",
            "at": plan["undone_at"],
            "plan_id": plan_id,
            "sheet": plan["target"]["sheet"],
            "column": column,
            "range": rng,
            "count": len(cells),
            "ok": True,
        }
    )
    return {
        "ok": True,
        "plan_id": plan_id,
        "target": plan["target"],
        "range": rng,
        "count": len(cells),
        "restored": restored,
        "mismatches": [],
    }


def list_history(limit: int = 50) -> list[dict]:
    root = paths.home() / "write_plans"
    if not root.exists():
        return []
    items = []
    now = int(time.time())
    for path in root.glob("*.json"):
        try:
            plan = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not plan.get("applied_at"):
            continue
        items.append(
            {
                "plan_id": plan.get("id"),
                "token": _plan_token(plan),
                "target": plan.get("target"),
                "start_row": plan.get("start_row"),
                "end_row": plan.get("end_row"),
                "count": len(plan.get("cells") or []),
                "applied_at": plan.get("applied_at"),
                "undone_at": plan.get("undone_at"),
                "expires_at": plan.get("expires_at"),
                "expired": int(plan.get("expires_at") or 0) < now,
                "needs_header": bool(plan.get("needs_header")),
                "role": plan.get("role"),
            }
        )
    items.sort(key=lambda item: item.get("applied_at") or "", reverse=True)
    return items[: max(1, min(limit, 200))]


def backup_bytes(plan_id: str, token: str, fmt: str) -> tuple[bytes, str, str]:
    plan = _verified_plan(plan_id, token)
    fmt = (fmt or "csv").lower()
    target = plan.get("target") or {}
    sheet = target.get("sheet") or ""
    column = target.get("column") or ""
    header = target.get("header") or ""
    cells = plan.get("cells") or []
    filename = f"write-backup-{plan_id}.{fmt}"

    if fmt == "xlsx":
        from io import BytesIO

        import openpyxl

        workbook = openpyxl.Workbook()
        meta = workbook.active
        meta.title = "备份信息"
        meta.append(["目标", f"{sheet}!{column}"])
        meta.append(["表头", header])
        meta.append(["范围", f"{plan.get('start_row')}:{plan.get('end_row')}"])
        meta.append(["写入时间", plan.get("applied_at") or ""])
        meta.append(["撤销时间", plan.get("undone_at") or ""])
        sheet_out = workbook.create_sheet("单元格")
        sheet_out.append(["行", "旧公式", "旧值", "新公式"])
        for cell in cells:
            row_number = sheet_out.max_row + 1
            sheet_out.cell(row=row_number, column=1, value=cell.get("row"))
            for column_index, key in ((2, "old_formula"), (4, "new_formula")):
                value = cell.get(key) or ""
                target = sheet_out.cell(
                    row=row_number, column=column_index, value=value
                )
                if value.startswith("="):
                    # Force formula text to stay text instead of being evaluated.
                    target.data_type = "s"
                    target.quotePrefix = True
            sheet_out.cell(
                row=row_number,
                column=3,
                value=cell.get("old_value") or "",
            )
        sheet_out.column_dimensions["A"].width = 8
        sheet_out.column_dimensions["B"].width = 40
        sheet_out.column_dimensions["C"].width = 24
        sheet_out.column_dimensions["D"].width = 40
        buffer = BytesIO()
        workbook.save(buffer)
        return (
            buffer.getvalue(),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            filename,
        )

    from io import StringIO
    import csv

    out = StringIO()
    writer = csv.writer(out)
    writer.writerow(["目标", f"{sheet}!{column}"])
    writer.writerow(["表头", header])
    writer.writerow(["范围", f"{plan.get('start_row')}:{plan.get('end_row')}"])
    writer.writerow(["写入时间", plan.get("applied_at") or ""])
    writer.writerow(["撤销时间", plan.get("undone_at") or ""])
    writer.writerow(
        [
            "说明",
            "公式列以文本导出，前缀单引号用于避免 Excel 把 = 开头内容当公式计算",
        ]
    )
    writer.writerow([])
    writer.writerow(["行", "旧公式", "旧值", "新公式"])

    def csv_formula(value: str) -> str:
        return f"'{value}" if value.startswith("=") else value

    for cell in cells:
        writer.writerow(
            [
                cell.get("row"),
                csv_formula(cell.get("old_formula") or ""),
                cell.get("old_value") or "",
                csv_formula(cell.get("new_formula") or ""),
            ]
        )
    return (
        out.getvalue().encode("utf-8-sig"),
        "text/csv; charset=utf-8",
        filename,
    )


def read_audit(limit: int = 20) -> list[dict]:
    path = paths.home() / "write_audit.jsonl"
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    out = []
    for line in lines[-max(1, min(limit, 200)):]:
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return list(reversed(out))


def _restore(
    analysis: dict,
    sheet: dict,
    rng: str,
    cells: list[dict],
    header_range: str | None = None,
    old_header: str = "",
) -> bool:
    try:
        if header_range:
            _write_range(analysis, sheet, header_range, [[old_header]])
        values = []
        for cell in cells:
            if cell.get("old_formula"):
                values.append(
                    [{"type": "formula", "text": cell["old_formula"]}]
                )
            else:
                values.append([cell.get("old_value") or ""])
        _write_range(analysis, sheet, rng, values)
        return True
    except Exception:  # noqa: BLE001
        return False

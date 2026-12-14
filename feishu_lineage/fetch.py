#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fetch a Feishu/Lark spreadsheet (metadata + values + formulas) via lark-cli.

Output JSON is consumed by feishu_lineage.analyze.

Usage:
  python -m feishu_lineage.fetch --url "https://xxx.feishu.cn/sheets/TOKEN" --out work/fetched.json
  python -m feishu_lineage.fetch --url "..." --sheets "Sheet1,Sheet2" --out work/fetched.json

Requires a ready user identity:
  lark-cli auth status
  lark-cli auth login --domain sheets
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from . import lookup, proc

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def log(msg: str) -> None:
    print(f"[fetch] {msg}", file=sys.stderr, flush=True)


def _cli_prefix() -> list[str]:
    return proc.lark_cli_prefix()


def run_cli(args: list[str], timeout: int = 180) -> dict:
    cmd = [*_cli_prefix(), *args]
    p = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    if p.returncode != 0:
        raise RuntimeError(
            f"lark-cli 调用失败 ({p.returncode}): {' '.join(cmd)}\n"
            f"STDOUT:\n{p.stdout[:4000]}\nSTDERR:\n{p.stderr[:4000]}"
        )
    text = p.stdout.strip()
    if not text:
        raise RuntimeError(f"lark-cli 没有返回内容: {' '.join(cmd)}")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"lark-cli 返回的不是 JSON: {text[:2000]}") from exc


def deep_find(obj, key: str):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from deep_find(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from deep_find(v, key)


def get_path(obj, path: list[str], default=None):
    cur = obj
    for key in path:
        if isinstance(cur, dict) and key in cur:
            cur = cur[key]
        else:
            return default
    return cur


def col_letter(n: int) -> str:
    """1-based column number -> A1 letter."""
    return lookup.index_to_column(n)


def cell_text(cell) -> str:
    """Normalize a Feishu cell object into display text."""
    if cell is None:
        return ""
    if isinstance(cell, bool):
        return "TRUE" if cell else "FALSE"
    if isinstance(cell, (int, float)):
        return str(cell)
    if isinstance(cell, str):
        return cell
    if isinstance(cell, list):
        return "".join(cell_text(x) for x in cell)
    if isinstance(cell, dict):
        formula = cell.get("formula")
        if isinstance(formula, str) and formula.startswith("="):
            return formula
        for key in ("text", "value", "formula", "name", "link"):
            if key in cell and cell[key] is not None:
                return cell_text(cell[key])
        return json.dumps(cell, ensure_ascii=False)
    return str(cell)


def extract_values(resp: dict) -> list:
    vr = get_path(resp, ["data", "valueRange"])
    if not isinstance(vr, dict):
        vr = get_path(resp, ["data", "value_range"])
    if isinstance(vr, dict) and isinstance(vr.get("values"), list):
        return vr["values"]
    for v in deep_find(resp, "values"):
        if isinstance(v, list):
            return v
    return []


def parse_info(resp: dict) -> tuple[str, list[dict]]:
    title = get_path(resp, ["data", "spreadsheet", "spreadsheet", "title"])
    if not title:
        title = get_path(resp, ["data", "spreadsheet", "title"])
    if not title:
        candidates = [v for v in deep_find(resp, "title") if isinstance(v, str)]
        title = candidates[0] if candidates else "未命名表格"

    sheets = get_path(resp, ["data", "sheets", "sheets"])
    if not isinstance(sheets, list):
        sheets = None
        for v in deep_find(resp, "sheets"):
            if isinstance(v, list) and v and isinstance(v[0], dict):
                sheets = v
                break
    if sheets is None:
        raise RuntimeError("无法从 +info 结果中找到 sheet 列表")

    parsed = []
    for i, s in enumerate(sheets):
        gp = s.get("grid_properties") or s.get("gridProperties") or {}
        parsed.append(
            {
                "sheet_id": s.get("sheet_id") or s.get("sheetId"),
                "title": s.get("title") or s.get("name") or f"Sheet{i + 1}",
                "row_count": gp.get("row_count")
                or gp.get("rowCount")
                or s.get("row_count")
                or s.get("rowCount"),
                "column_count": gp.get("column_count")
                or gp.get("columnCount")
                or s.get("column_count")
                or s.get("columnCount"),
                "index": s.get("index", i),
                "hidden": bool(s.get("hidden", False)),
            }
        )
    return title, parsed


def token_from_url(url: str) -> str:
    m = re.search(r"/(?:sheets|wiki)/([A-Za-z0-9]+)", url or "")
    if not m:
        raise ValueError("无法从 URL 中解析 spreadsheet token，请改用 --spreadsheet-token")
    return m.group(1)


def dims(grid: list) -> list[int]:
    if not grid:
        return [0, 0]
    return [len(grid), max((len(r) for r in grid), default=0)]


def combine_grids(fgrid: list, vgrid: list) -> list:
    """Merge formula-rendered and value-rendered grids into cells: {"v": value, "f": formula}."""
    nrows = max(len(fgrid), len(vgrid))
    ncols = 0
    for grid in (fgrid, vgrid):
        for row in grid:
            ncols = max(ncols, len(row))

    out = []
    for i in range(nrows):
        row = []
        for j in range(ncols):
            fcell = fgrid[i][j] if i < len(fgrid) and j < len(fgrid[i]) else None
            vcell = vgrid[i][j] if i < len(vgrid) and j < len(vgrid[i]) else None
            ft = cell_text(fcell)
            vt = cell_text(vcell)
            formula = ft if ft.startswith("=") else ""
            value = vt
            if not value and not formula:
                value = ft
            row.append({"v": value, "f": formula} if (formula or value) else None)
        out.append(row)
    return out


def trim_grid(grid: list) -> tuple[list, list[int]]:
    last_row = -1
    last_col = -1
    for i, row in enumerate(grid):
        for j, cell in enumerate(row):
            if cell and (cell.get("v") or cell.get("f")):
                last_row = i
                last_col = max(last_col, j)
    if last_row < 0:
        return [], [0, 0]

    trimmed = []
    for i in range(last_row + 1):
        row = list(grid[i][: last_col + 1])
        row += [None] * (last_col + 1 - len(row))
        trimmed.append(row)
    return trimmed, [last_row + 1, last_col + 1]


def read_sheet(
    token: str,
    sheet: dict,
    max_rows: int,
    max_cols: int,
    identity: str,
    sleep: float,
) -> tuple[list, dict]:
    rows = int(sheet.get("row_count") or 1000)
    cols = int(sheet.get("column_count") or 26)
    rows = max(1, min(rows, max_rows))
    cols = max(1, min(cols, max_cols))
    a1 = f"A1:{col_letter(cols)}{rows}"

    common = [
        "sheets",
        "+read",
        "--spreadsheet-token",
        token,
        "--sheet-id",
        sheet["sheet_id"],
        "--range",
        a1,
        "--as",
        identity,
    ]

    log(f"读取「{sheet['title']}」公式 ({a1}) ...")
    fresp = run_cli([*common, "--value-render-option", "Formula"])
    time.sleep(sleep)

    log(f"读取「{sheet['title']}」值 ({a1}) ...")
    vresp = run_cli([*common, "--value-render-option", "UnformattedValue"])
    time.sleep(sleep)

    fgrid = extract_values(fresp)
    vgrid = extract_values(vresp)
    meta = {
        "requested_rows": rows,
        "requested_cols": cols,
        "sheet_row_count": sheet.get("row_count"),
        "sheet_column_count": sheet.get("column_count"),
        "formula_dims": dims(fgrid),
        "value_dims": dims(vgrid),
    }
    return combine_grids(fgrid, vgrid), meta


def fetch_workbook(
    *,
    url: str | None = None,
    spreadsheet_token: str | None = None,
    sheets: str | None = None,
    out: str | Path = "work/fetched.json",
    identity: str = "user",
    max_rows: int = 5000,
    max_cols: int = 200,
    sleep: float = 0.3,
) -> dict:
    """Read the requested sheets and write fetched.json; return the payload."""
    if not url and not spreadsheet_token:
        raise ValueError("必须提供 url 或 spreadsheet_token")

    token = spreadsheet_token or token_from_url(url or "")

    if url:
        info = run_cli(["sheets", "+info", "--url", url, "--as", identity])
    else:
        info = run_cli(
            ["sheets", "+info", "--spreadsheet-token", token, "--as", identity]
        )

    title, parsed_sheets = parse_info(info)
    log(f"表格「{title}」，共 {len(parsed_sheets)} 张 sheet")

    wanted = None
    if sheets:
        wanted = {s.strip().lower() for s in sheets.split(",") if s.strip()}

    def match(s: dict) -> bool:
        if not wanted:
            return True
        title_l = (s.get("title") or "").lower()
        id_l = (s.get("sheet_id") or "").lower()
        return title_l in wanted or (id_l and id_l in wanted)

    selected = [s for s in parsed_sheets if match(s)]
    if wanted:
        found_titles = {(s.get("title") or "").lower() for s in selected}
        found_ids = {(s.get("sheet_id") or "").lower() for s in selected}
        missing = wanted - found_titles - found_ids
        if missing:
            log(f"警告：没有找到这些 sheet：{', '.join(sorted(missing))}")

    warnings = []
    result_sheets = []

    for s in selected:
        if not s.get("sheet_id"):
            warnings.append(f"{s.get('title')}: 缺少 sheet_id，跳过")
            continue
        try:
            grid, meta = read_sheet(
                token, s, max_rows, max_cols, identity, sleep
            )
            grid, used = trim_grid(grid)
            if not grid:
                warnings.append(f"{s['title']}: 没有数据")
            if s.get("row_count") and int(s["row_count"]) > meta["requested_rows"]:
                warnings.append(
                    f"{s['title']}: 原有 {s['row_count']} 行，只读取了前 {meta['requested_rows']} 行"
                )
            if (
                s.get("column_count")
                and int(s["column_count"]) > meta["requested_cols"]
            ):
                warnings.append(
                    f"{s['title']}: 原有 {s['column_count']} 列，只读取了前 {meta['requested_cols']} 列"
                )
            result_sheets.append(
                {
                    "sheet_id": s["sheet_id"],
                    "title": s["title"],
                    "index": s.get("index"),
                    "hidden": s.get("hidden", False),
                    "sheet_row_count": s.get("row_count"),
                    "sheet_column_count": s.get("column_count"),
                    "used_rows": used[0],
                    "used_columns": used[1],
                    "read_meta": meta,
                    "rows": grid,
                }
            )
            log(f"完成「{s['title']}」：{used[0]} 行 × {used[1]} 列")
        except Exception as exc:  # noqa: BLE001 - keep going for other sheets
            msg = f"{s['title']}: 读取失败 - {exc}"
            warnings.append(msg)
            log(f"错误：{msg}")

    payload = {
        "fetched_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "source_url": url,
        "spreadsheet_token": token,
        "spreadsheet_title": title,
        "identity": identity,
        "sheets": result_sheets,
        "warnings": warnings,
    }

    out_path = Path(out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    log(f"已写入 {out_path}（{len(result_sheets)} 张 sheet）")
    return payload


def main() -> int:
    ap = argparse.ArgumentParser(description="读取飞书表格的值和公式，输出 fetched.json")
    ap.add_argument("--url", help="飞书表格 URL")
    ap.add_argument("--spreadsheet-token", help="表格 token（与 --url 二选一）")
    ap.add_argument("--sheets", help="逗号分隔的 sheet 名称或 ID；默认全部")
    ap.add_argument("--out", default="work/fetched.json", help="输出 JSON 路径")
    ap.add_argument("--identity", default="user", choices=["user", "bot"])
    ap.add_argument("--max-rows", type=int, default=5000, help="每张 sheet 最多读取行数")
    ap.add_argument("--max-cols", type=int, default=200, help="每张 sheet 最多读取列数")
    ap.add_argument("--sleep", type=float, default=0.3, help="每次 API 调用之间的等待秒数")
    args = ap.parse_args()

    if not args.url and not args.spreadsheet_token:
        ap.error("必须提供 --url 或 --spreadsheet-token")

    fetch_workbook(
        url=args.url,
        spreadsheet_token=args.spreadsheet_token,
        sheets=args.sheets,
        out=args.out,
        identity=args.identity,
        max_rows=args.max_rows,
        max_cols=args.max_cols,
        sleep=args.sleep,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

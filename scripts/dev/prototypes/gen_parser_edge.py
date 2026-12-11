#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prototype fixture: formula parser edge cases."""
from __future__ import annotations

import json
from pathlib import Path


def cell(value: str = "", formula: str = ""):
    if not value and not formula:
        return None
    return {"v": str(value), "f": formula}


def make_sheet(title: str, headers: list[str], rows: list[list[tuple[str, str]]]):
    grid = [[cell(h) for h in headers]]
    for row in rows:
        grid.append([cell(v, f) for v, f in row])
    return {
        "sheet_id": title,
        "title": title,
        "index": 0,
        "hidden": False,
        "sheet_row_count": 200,
        "sheet_column_count": 20,
        "used_rows": len(grid),
        "used_columns": max(len(r) for r in grid),
        "read_meta": {},
        "rows": grid,
    }


summary_headers = [
    "客户",
    "引号跨表",
    "字符串",
    "动态",
    "外部",
    "循环A",
    "循环B",
    "命名区域",
    "整列",
    "整行",
    "数组",
    "VLOOKUP",
    "引号表",
    "纯字符串",
]

summary_rows = [
    [
        ("甲公司", ""),
        ("", "='订单 明细'!B2"),
        ("", '=IF(A2="A1",1,0)'),
        ("", '=INDIRECT("订单 明细!C2")'),
        (
            "",
            '=IMPORTRANGE("https://example.feishu.cn/sheets/EXT","\'外部 表\'!A1:B2")',
        ),
        ("", "=G2+1"),
        ("", "=F2+1"),
        ("", "=SUM(MyRange)"),
        ("", "=SUM('订单 明细'!C:C)"),
        ("", "=SUM(2:2)"),
        ("", "=ARRAYFORMULA('订单 明细'!B2:B4*2)"),
        ("", "=VLOOKUP(A2,'订单 明细'!A:B,2,FALSE)"),
        ("", "='Bob''s 表'!A1"),
        ("", '=IF("A1"="x",1,0)'),
    ]
]

orders_headers = ["订单号", "金额", "备注"]
orders_rows = [
    [("A001", ""), ("1000", ""), ("首单", "")],
    [("A002", ""), ("2000", ""), ("加急", "")],
]

bob_headers = ["值"]
bob_rows = [[("42", "")]]

root = Path(__file__).resolve().parents[3] / "work" / "prototypes"
root.mkdir(parents=True, exist_ok=True)
data = {
    "fetched_at": "2026-12-11T00:00:00+08:00",
    "source_url": "https://example.feishu.cn/sheets/EDGE",
    "spreadsheet_token": "EDGE",
    "spreadsheet_title": "解析边界测试",
    "identity": "user",
    "sheets": [
        make_sheet("汇总", summary_headers, summary_rows),
        make_sheet("订单 明细", orders_headers, orders_rows),
        make_sheet("Bob's 表", bob_headers, bob_rows),
    ],
    "warnings": [],
}
(root / "parser_edge_fetched.json").write_text(
    json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
)
print("wrote", root / "parser_edge_fetched.json")

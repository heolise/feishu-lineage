#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a large synthetic analysis.json for frontend/prompt perf tests."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def col_letter(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def build(sheets: int, cols: int) -> dict:
    out_sheets = []
    total_source = total_formula = 0
    for s in range(sheets):
        title = f"表{s + 1}"
        columns = []
        edges = []
        for j in range(cols):
            letter = col_letter(j)
            if j < 10:
                role = "source"
                total_source += 1
                columns.append(
                    {
                        "letter": letter,
                        "name": f"字段{letter}",
                        "role": role,
                        "non_empty": 100,
                        "formula_count": 0,
                        "formula_ratio": 0,
                        "sample_values": [],
                        "patterns": [],
                        "dependencies": [],
                    }
                )
                continue

            total_formula += 1
            prev = col_letter(j - 1)
            deps = [
                {"sheet": title, "column": "A", "count": 100},
                {"sheet": title, "column": prev, "count": 100},
            ]
            formula = f"=A#+{j}"
            columns.append(
                {
                    "letter": letter,
                    "name": f"计算{letter}",
                    "role": "formula",
                    "non_empty": 100,
                    "formula_count": 100,
                    "formula_ratio": 1,
                    "sample_values": [],
                    "patterns": [
                        {
                            "formula": formula,
                            "count": 100,
                            "example_cell": f"{letter}2",
                            "example_formula": f"=A2+{j}",
                            "sample_value": "",
                            "dependencies": [
                                {"sheet": title, "column": "A"},
                                {"sheet": title, "column": prev},
                            ],
                            "dynamic": False,
                            "external": [],
                        }
                    ],
                    "dependencies": deps,
                }
            )
            for d in deps:
                edges.append(
                    {
                        "from_sheet": title,
                        "from_col": letter,
                        "from_name": f"计算{letter}",
                        "to_sheet": d["sheet"],
                        "to_col": d["column"],
                        "count": d["count"],
                    }
                )

        out_sheets.append(
            {
                "sheet_id": f"sheet{s}",
                "title": title,
                "header_row": 1,
                "row_count": 101,
                "column_count": cols,
                "columns": columns,
                "edges": edges,
                "cross_sheet_edges": [],
                "warnings": [],
            }
        )

    return {
        "spreadsheet": {
            "title": f"大规模测试 {sheets}×{cols}",
            "url": "https://example.feishu.cn/sheets/LARGE",
            "token": "LARGE",
            "fetched_at": "2026-12-11T00:00:00+08:00",
        },
        "generated_at": "2026-12-11T00:00:00+08:00",
        "sheets": out_sheets,
        "global": {
            "role_counts": {
                "source": total_source,
                "formula": total_formula,
                "mixed": 0,
                "empty": 0,
            },
            "sheet_edges": [],
            "external_refs": [],
            "cycles": [],
            "warnings": [],
        },
    }


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[3] / "work" / "prototypes"
    root.mkdir(parents=True, exist_ok=True)
    for sheets, cols, name in [
        (5, 40, "large_analysis_5x40.json"),
        (10, 60, "large_analysis_10x60.json"),
    ]:
        data = build(sheets, cols)
        path = root / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        print(path, f"{path.stat().st_size / 1024:.1f} KB")

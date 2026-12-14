#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Seed a Feishu spreadsheet with the demo dataset used by the UI tests.

Usage:
  python -I scripts/dev/seed_test_sheet.py \
    --spreadsheet-token <TOKEN> \
    --orders-sheet-id <SHEET_ID> \
    --summary-sheet-id <SHEET_ID>

The target spreadsheet must already have two sheets; this script only writes
cells. Formulas MUST be written as {"type": "formula", "text": "=..."}; a plain
string starting with "=" is stored as text by the Feishu API.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def cli_prefix() -> list[str]:
    """Resolve lark-cli; prefer the real .exe because cmd.exe mangles JSON quotes."""
    exe = shutil.which("lark-cli") or "lark-cli"
    if os.name == "nt":
        cand = (
            Path(exe).resolve().parent
            / "node_modules"
            / "@larksuite"
            / "cli"
            / "bin"
            / "lark-cli.exe"
        )
        if cand.exists():
            return [str(cand)]
        if exe.lower().endswith((".cmd", ".bat")):
            return [os.environ.get("ComSpec", "cmd.exe"), "/c", exe]
    return [exe]


def run(args: list[str]) -> dict:
    cmd = [*cli_prefix(), *args]
    p = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if p.returncode != 0 or not p.stdout.strip():
        raise RuntimeError(
            f"lark-cli failed rc={p.returncode}\nCMD: {cmd}\n"
            f"STDOUT: {p.stdout}\nSTDERR: {p.stderr}"
        )
    return json.loads(p.stdout)


def formula(text: str) -> dict:
    return {"type": "formula", "text": text}


ORDERS = [
    ["订单号", "客户", "金额", "税率", "税额", "含税金额", "备注"],
    ["A001", "甲公司", 1000, 0.13, formula("=C2*D2"), formula("=C2+E2"), "首单"],
    ["A002", "乙公司", 2000, 0.13, formula("=C3*D3"), formula("=C3+E3"), "加急"],
    [
        "A003",
        "甲公司",
        500,
        0.13,
        formula("=C4*D4"),
        formula("=C4+E4"),
        formula('=IF(C4>800,"大单","小单")'),
    ],
    ["A004", "丙公司", 1200, 0.09, formula("=C5*D5"), formula("=C5+E5"), "新客户"],
    ["A005", "乙公司", 800, 0.09, formula("=C6*D6"), formula("=C6+E6"), ""],
]

SUMMARY = [
    ["客户", "订单数", "总金额", "平均金额", "动态引用"],
    [
        "甲公司",
        formula("=COUNTIF(订单!B:B,A2)"),
        formula("=SUMIF(订单!B:B,A2,订单!F:F)"),
        formula("=C2/B2"),
        formula('=INDIRECT("订单!C2")'),
    ],
    [
        "乙公司",
        formula("=COUNTIF(订单!B:B,A3)"),
        formula("=SUMIF(订单!B:B,A3,订单!F:F)"),
        formula("=C3/B3"),
        formula('=INDIRECT("订单!C3")'),
    ],
    [
        "丙公司",
        formula("=COUNTIF(订单!B:B,A4)"),
        formula("=SUMIF(订单!B:B,A4,订单!F:F)"),
        formula("=C4/B4"),
        formula('=INDIRECT("订单!C4")'),
    ],
]


def write(token: str, sheet_id: str, rng: str, values: list) -> None:
    resp = run(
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
        ]
    )
    data = resp.get("data", {})
    print(
        f"write {rng}: {data.get('updatedCells')} cells, "
        f"revision={data.get('revision')}"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="写入飞书测试表演示数据")
    ap.add_argument("--spreadsheet-token", required=True)
    ap.add_argument("--orders-sheet-id", required=True)
    ap.add_argument("--summary-sheet-id", required=True)
    args = ap.parse_args()

    write(args.spreadsheet_token, args.orders_sheet_id, "A1:G6", ORDERS)
    write(args.spreadsheet_token, args.summary_sheet_id, "A1:E4", SUMMARY)
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

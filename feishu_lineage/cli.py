#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""feishu-lineage CLI: analyze, UI, MCP, context, validate, requests."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import webbrowser
from pathlib import Path

from . import __version__, bridge, paths, pipeline
from .context import build_context
from .validate import validate_formula


def cmd_analyze(args: argparse.Namespace) -> int:
    data = pipeline.analyze_url(
        args.url,
        sheets=args.sheets,
        header_row=args.header_row,
        analysis_out=args.out or None,
    )
    out = Path(args.out).expanduser() if args.out else paths.analysis_path()
    print(
        json.dumps(
            {
                "ok": True,
                "analysis_path": str(out.resolve()),
                "title": (data.get("spreadsheet") or {}).get("title"),
                "sheets": [
                    s.get("title") for s in data.get("sheets") or []
                ],
                "role_counts": (data.get("global") or {}).get("role_counts"),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_sheets(args: argparse.Namespace) -> int:
    print(
        json.dumps(
            pipeline.list_sheets(args.url), ensure_ascii=False, indent=2
        )
    )
    return 0


def cmd_ui(args: argparse.Namespace) -> int:
    import uvicorn

    url = f"http://127.0.0.1:{args.port}"
    if not args.no_open:
        webbrowser.open(url)
    uvicorn.run(
        "feishu_lineage.web_api:app",
        host="127.0.0.1",
        port=args.port,
        log_level="info",
    )
    return 0


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import main as mcp_main

    mcp_main()
    return 0


def cmd_context(args: argparse.Namespace) -> int:
    data = pipeline.load_analysis()
    sheet = next(
        (
            item
            for item in data.get("sheets") or []
            if item.get("title") == args.sheet
        ),
        None,
    )
    row = args.row or (int((sheet or {}).get("header_row") or 1) + 1)
    context = build_context(
        data,
        {"sheet": args.sheet, "column": args.column, "row": row},
        [],
        args.intent,
        analysis_path=paths.analysis_path(),
    )
    print(json.dumps(context, ensure_ascii=False, indent=2))
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    data = pipeline.load_analysis()
    errors, warnings = validate_formula(data, args.sheet, args.formula)
    print(
        json.dumps(
            {"ok": not errors, "errors": errors, "warnings": warnings},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


def cmd_requests(args: argparse.Namespace) -> int:
    print(
        json.dumps(
            {"requests": bridge.list_requests(args.status)},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_submit(args: argparse.Namespace) -> int:
    result = bridge.submit_formula(
        args.request_id,
        args.formula,
        args.explanation,
        args.assumption or [],
        args.warning or [],
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


def cmd_doctor(args: argparse.Namespace) -> int:
    try:
        completed = subprocess.run(
            "lark-cli auth status",
            shell=True,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"无法调用 lark-cli：{exc}", file=sys.stderr)
        return 1
    print(completed.stdout.strip() or completed.stderr.strip())
    return completed.returncode


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="feishu-lineage",
        description="飞书表格数据血缘工作台（CLI + MCP + Web UI）",
    )
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("analyze", help="分析飞书表格并写入 analysis.json")
    p.add_argument("--url", required=True)
    p.add_argument("--sheets", help="逗号分隔的 sheet 名称/ID；默认全部")
    p.add_argument("--header-row", type=int, dest="header_row")
    p.add_argument("--out", help="analysis.json 输出路径")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("sheets", help="获取表格的可选 sheet 列表")
    p.add_argument("--url", required=True)
    p.set_defaults(func=cmd_sheets)

    p = sub.add_parser("ui", help="启动随包 Web UI")
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--no-open", action="store_true")
    p.set_defaults(func=cmd_ui)

    p = sub.add_parser("mcp", help="启动 MCP stdio server")
    p.set_defaults(func=cmd_mcp)

    p = sub.add_parser("context", help="输出某目标列的 schema/公式上下文")
    p.add_argument("--sheet", required=True)
    p.add_argument("--column", required=True)
    p.add_argument("--row", type=int, default=None)
    p.add_argument("--intent", default="")
    p.set_defaults(func=cmd_context)

    p = sub.add_parser("validate", help="校验一个飞书公式")
    p.add_argument("--sheet", required=True)
    p.add_argument("--formula", required=True)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("requests", help="查看 UI 创建的公式请求")
    p.add_argument("--status", choices=["pending", "completed", "invalid"])
    p.set_defaults(func=cmd_requests)

    p = sub.add_parser("submit", help="提交 Agent 生成的公式（CLI fallback）")
    p.add_argument("--request-id", required=True)
    p.add_argument("--formula", required=True)
    p.add_argument("--explanation", default="")
    p.add_argument("--assumption", action="append")
    p.add_argument("--warning", action="append")
    p.set_defaults(func=cmd_submit)

    p = sub.add_parser("doctor", help="检查 lark-cli 登录状态")
    p.set_defaults(func=cmd_doctor)
    return ap


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return args.func(args)
    except FileNotFoundError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"错误：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

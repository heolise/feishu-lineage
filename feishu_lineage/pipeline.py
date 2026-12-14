"""Run the Feishu fetch/analyze scripts inside the installed package."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from . import paths

ROOT = Path(__file__).resolve().parent.parent


def _run_module(module: str, args: list[str], timeout: int = 900) -> None:
    cmd = [sys.executable, "-m", f"feishu_lineage.{module}", *args]
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(
            f"{module} 失败（退出码 {proc.returncode}）：{detail[-2000:]}"
        )


def analyze_url(
    url: str,
    sheets: str | None = None,
    header_row: int | None = None,
    analysis_out: str | Path | None = None,
) -> dict:
    """Fetch a Feishu spreadsheet and write the lineage analysis."""
    base = paths.home()
    fetched = base / "fetched.json"
    out = Path(analysis_out).expanduser() if analysis_out else paths.analysis_path()
    out.parent.mkdir(parents=True, exist_ok=True)

    fetch_args = ["--url", url, "--out", str(fetched)]
    if sheets:
        fetch_args += ["--sheets", sheets]
    _run_module("fetch", fetch_args, timeout=900)

    analyze_args = ["--input", str(fetched), "--out", str(out)]
    if header_row:
        analyze_args += ["--header-row", str(header_row)]
    _run_module("analyze", analyze_args, timeout=300)

    return json.loads(out.read_text(encoding="utf-8"))


def load_analysis() -> dict:
    path = paths.analysis_path()
    if not path.exists():
        raise FileNotFoundError(
            f"找不到分析数据：{path}。请先运行 `feishu-lineage analyze --url ...`。"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def list_sheets(url: str) -> dict:
    """Return the sheet titles/IDs available in a spreadsheet (no cell reads)."""
    from . import fetch

    info = fetch.run_cli(
        ["sheets", "+info", "--url", url, "--as", "user"], timeout=120
    )
    title, sheets = fetch.parse_info(info)
    return {
        "title": title,
        "sheets": [
            {
                "title": sheet.get("title"),
                "sheet_id": sheet.get("sheet_id"),
                "hidden": bool(sheet.get("hidden")),
                "row_count": sheet.get("row_count"),
                "column_count": sheet.get("column_count"),
            }
            for sheet in sheets
        ],
    }

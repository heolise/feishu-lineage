"""Run the Feishu fetch/analyze pipeline inside the installed package."""
from __future__ import annotations

import json
from pathlib import Path

from . import analyze, fetch, paths


def analyze_url(
    url: str,
    sheets: str | None = None,
    header_row: int | None = None,
    analysis_out: str | Path | None = None,
) -> dict:
    """Fetch a Feishu spreadsheet and write the lineage analysis."""
    base = paths.home()
    fetched_path = base / "fetched.json"
    out = Path(analysis_out).expanduser() if analysis_out else paths.analysis_path()
    out.parent.mkdir(parents=True, exist_ok=True)

    fetched = fetch.fetch_workbook(
        url=url,
        sheets=sheets,
        out=fetched_path,
    )
    data = analyze.analyze_fetched(
        fetched,
        header_row=header_row,
    )
    out.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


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

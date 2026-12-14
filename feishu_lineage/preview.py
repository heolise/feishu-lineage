"""Read-only sheet preview and row classification for the workbench."""
from __future__ import annotations

import json
import re

from . import paths

TOTAL_WORDS = ("合计", "总计", "汇总", "小计", "total")
PREVIEW_HEAD_ROWS = 12
PREVIEW_TAIL_ROWS = 8
PREVIEW_MAX_ROWS = PREVIEW_HEAD_ROWS + PREVIEW_TAIL_ROWS
PREVIEW_MAX_COLUMNS = 8
TOTAL_FORMULA_RE = re.compile(
    r"^=\s*(SUM|SUBTOTAL|COUNT|COUNTA|AVERAGE|AVERAGEIF|COUNTIF)\s*\(",
    re.IGNORECASE,
)


class PreviewError(Exception):
    pass


def _fetched() -> dict | None:
    path = paths.home() / "fetched.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _text(cell) -> str:
    if not cell:
        return ""
    return str(cell.get("v") or cell.get("f") or "").strip()


def _formula(cell) -> str:
    if not cell:
        return ""
    return str(cell.get("f") or "").strip()


def classify_sheet(analysis: dict, sheet_title: str) -> dict:
    fetched = _fetched()
    if not fetched:
        raise PreviewError("找不到 fetched.json，请重新分析")
    source = next(
        (s for s in fetched.get("sheets") or [] if s.get("title") == sheet_title),
        None,
    )
    analyzed = next(
        (s for s in analysis.get("sheets") or [] if s.get("title") == sheet_title),
        None,
    )
    if not source or not analyzed:
        raise PreviewError("找不到该 sheet 的预览数据")

    rows = source.get("rows") or []
    header_row = int(analyzed.get("header_row") or 1)
    columns = analyzed.get("columns") or []
    display_indices = [
        i
        for i, col in enumerate(columns)
        if col.get("role") != "empty"
    ][:PREVIEW_MAX_COLUMNS]
    if not display_indices:
        display_indices = list(range(min(PREVIEW_MAX_COLUMNS, len(columns))))
    display_columns = [columns[i] for i in display_indices]
    classified = []
    data_rows = []

    for index, row in enumerate(rows, start=1):
        all_cells = []
        non_empty = 0
        formulas = []
        texts = []
        for col in columns:
            letter = col.get("letter")
            col_index = 0
            for ch in letter or "":
                col_index = col_index * 26 + (ord(ch.upper()) - 64)
            col_index -= 1
            cell = (
                row[col_index]
                if row and 0 <= col_index < len(row)
                else None
            )
            value = _text(cell)
            formula = _formula(cell)
            if value or formula:
                non_empty += 1
            if formula:
                formulas.append(formula)
            if value:
                texts.append(value)
            all_cells.append({"value": value, "formula": formula})

        first_text = next((t for t in texts if t), "")
        if index < header_row:
            row_type = "title" if index == 1 else "subtitle"
        elif index == header_row:
            row_type = "header"
        elif not non_empty:
            row_type = "empty"
        elif any(TOTAL_FORMULA_RE.match(f) for f in formulas) or any(
            first_text.strip().lower().startswith(word.lower())
            for word in TOTAL_WORDS
        ):
            row_type = "total"
        elif non_empty == 1 and len(first_text) >= 12:
            row_type = "note"
        else:
            row_type = "data"
            data_rows.append(index)

        classified.append(
            {
                "row": index,
                "type": row_type,
                "non_empty": non_empty,
                "cells": [all_cells[i] for i in display_indices],
            }
        )

    omitted = 0
    head_count = 0
    display_rows = classified
    if len(classified) > PREVIEW_MAX_ROWS:
        display_rows = (
            classified[:PREVIEW_HEAD_ROWS] + classified[-PREVIEW_TAIL_ROWS:]
        )
        omitted = len(classified) - len(display_rows)
        head_count = PREVIEW_HEAD_ROWS

    return {
        "sheet": sheet_title,
        "header_row": header_row,
        "row_count": len(rows),
        "data_start_row": data_rows[0] if data_rows else None,
        "data_end_row": data_rows[-1] if data_rows else None,
        "columns": [
            {
                "letter": col.get("letter"),
                "name": col.get("name"),
                "role": col.get("role"),
            }
            for col in display_columns
        ],
        "rows": display_rows,
        "omitted": omitted,
        "head_count": head_count,
        "total_columns": len(columns),
    }


def data_range(analysis: dict, sheet_title: str) -> tuple[int | None, int | None]:
    try:
        info = classify_sheet(analysis, sheet_title)
    except PreviewError:
        return None, None
    return info.get("data_start_row"), info.get("data_end_row")

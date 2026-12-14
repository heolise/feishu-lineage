#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate generated Feishu formulas and API requests against analysis.json."""
from __future__ import annotations

import re

from . import analyze as lineage

WHOLE_ROW_RE = re.compile(r"(?<![A-Za-z0-9_$])\d+:\d+(?![A-Za-z0-9_])")
PLACEHOLDER_RE = re.compile(r"(?<![A-Za-z0-9_$])[A-Za-z]{1,3}#")
TARGET_COLUMN_RE = re.compile(r"^[A-Za-z]{1,3}$")


def _sheets(analysis: dict) -> list[dict]:
    return analysis.get("sheets") or []


def _titles(analysis: dict) -> list[str]:
    return [s.get("title") or "" for s in _sheets(analysis)]


def _columns(analysis: dict) -> dict[str, set[str]]:
    return {
        s.get("title") or "": {
            c.get("letter")
            for c in (s.get("columns") or [])
            if c.get("role") != "empty" and c.get("letter")
        }
        for s in _sheets(analysis)
    }


def validate_request(analysis: dict, req: dict) -> list[str]:
    """Return user-facing errors for a formula request; empty means valid."""
    errors: list[str] = []
    titles = set(_titles(analysis))
    columns = _columns(analysis)

    target = req.get("target") or {}
    target_sheet = target.get("sheet")
    target_column = target.get("column")
    if not target_sheet:
        errors.append("缺少目标 sheet")
    elif target_sheet not in titles:
        errors.append(f"目标 sheet 不存在：{target_sheet}")
    elif not target_column:
        errors.append("缺少目标列")
    elif not TARGET_COLUMN_RE.fullmatch(str(target_column)):
        errors.append(
            f"目标列格式不合法：{target_column}（应为 A、H、AA 这类列字母）"
        )

    for f in req.get("fields") or []:
        sheet = f.get("sheet")
        column = f.get("column")
        if not sheet or sheet not in titles:
            errors.append(f"字段所在 sheet 不存在：{sheet}")
        elif not column or column not in columns.get(sheet, set()):
            errors.append(f"字段列不存在：{sheet}!{column}")

    return errors


def validate_formula(
    analysis: dict,
    target_sheet: str,
    formula: str,
    target_column: str | None = None,
) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for a model-generated formula."""
    errors: list[str] = []
    warnings: list[str] = []
    formula = (formula or "").strip()

    if target_column:
        sheet = next(
            (s for s in _sheets(analysis) if s.get("title") == target_sheet),
            None,
        )
        col = None
        if sheet:
            col = next(
                (
                    c
                    for c in (sheet.get("columns") or [])
                    if str(c.get("letter") or "").upper()
                    == str(target_column).upper()
                ),
                None,
            )
        if col and col.get("role") == "source":
            warnings.append(
                "目标列是源数据列，包含人工录入，当前版本不可写回（仅生成公式）"
            )

    if not formula.startswith("="):
        errors.append("公式必须以 = 开头")
    formula_without_strings = re.sub(r'"(?:[^"]|"")*"', "", formula)
    if PLACEHOLDER_RE.search(formula_without_strings):
        errors.append("公式包含 # 占位符（模型返回了归一化模式）")

    titles = _titles(analysis)
    columns = _columns(analysis)
    parsed = lineage.parse_formula_refs(formula, target_sheet, titles)

    for dep in parsed.get("deps") or []:
        sheet = dep.get("sheet")
        column = dep.get("column")
        if sheet not in columns or column not in columns.get(sheet, set()):
            errors.append(f"引用了不存在的列：{sheet}!{column}")

    for u in parsed.get("unresolved") or []:
        raw = u.get("raw") or ""
        sheet = u.get("sheet")
        if sheet and sheet not in titles:
            errors.append(f"引用了不存在的 sheet：{sheet}（{raw}）")
        else:
            warnings.append(f"无法解析的引用：{raw}（{u.get('reason', '')}）")

    if parsed.get("dynamic"):
        warnings.append("含 INDIRECT/OFFSET 动态引用，无法静态追踪")
    if WHOLE_ROW_RE.search(formula):
        warnings.append("含整行引用（如 2:2），无法映射到列")
    if (
        not parsed.get("deps")
        and not parsed.get("external")
        and not parsed.get("dynamic")
        and not parsed.get("unresolved")
    ):
        warnings.append("公式没有解析到单元格引用，可能用了命名区域或常量")

    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))

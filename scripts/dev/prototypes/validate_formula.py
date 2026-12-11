#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Prototype: validate generated formulas against analysis.json."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / '.claude' / 'skills' / 'feishu-lineage' / 'scripts'))
import analyze_lineage as al  # noqa: E402

analysis = json.loads((ROOT / 'work' / 'analysis.json').read_text(encoding='utf-8'))
titles = [s['title'] for s in analysis['sheets']]
valid = {
    (s['title'], c['letter'])
    for s in analysis['sheets']
    for c in s['columns']
    if c['role'] != 'empty'
}
valid_titles = set(titles)


def validate(formula: str) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    if not formula.startswith('='):
        errors.append('formula does not start with =')
    if '#' in formula:
        errors.append('formula contains # placeholder')
    parsed = al.parse_formula_refs(formula, '汇总', titles)
    for dep in parsed['deps']:
        key = (dep['sheet'], dep['column'])
        if key not in valid:
            errors.append(f'unknown reference {dep["sheet"]}!{dep["column"]}')
    for u in parsed['unresolved']:
        warnings.append(f'unresolved: {u.get("raw") or u}')
    if parsed['dynamic']:
        warnings.append('dynamic reference (INDIRECT/OFFSET)')
    if re.search(r'(?<![A-Za-z0-9_$])\d+:\d+', formula):
        warnings.append('whole-row reference')
    return errors, warnings


cases = [
    "=SUMIF('订单'!B:B,A2,'订单'!F:F)",
    '=IF(C2>1000,"大单","小单")',
    "=SUMIF('不存在'!B:B,A2,'订单'!F:F)",
    '=SUM(订单!Z:Z)',
    '=A#',
    '=INDIRECT("订单!C2")',
    '=SUM(2:2)',
    "=SUM('订单'!C:C)",
]

for f in cases:
    errors, warnings = validate(f)
    print(f)
    print('  errors:', errors or '—')
    print('  warnings:', warnings or '—')

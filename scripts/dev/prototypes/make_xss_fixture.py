#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create an analysis fixture with a malicious field name.

Used to verify whether the HTML report / Mermaid labels escape spreadsheet
content. Output: work/prototypes/xss_analysis.json
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "work" / "prototypes"
OUT.mkdir(parents=True, exist_ok=True)

analysis = json.loads((ROOT / "work" / "analysis.json").read_text(encoding="utf-8"))
analysis["spreadsheet"]["title"] = "XSS 原型测试"
analysis["sheets"][0]["columns"][0]["name"] = (
    '</div><script>document.title="XSS-EXECUTED"</script>'
)
(OUT / "xss_analysis.json").write_text(
    json.dumps(analysis, ensure_ascii=False), encoding="utf-8"
)
print("wrote", OUT / "xss_analysis.json")

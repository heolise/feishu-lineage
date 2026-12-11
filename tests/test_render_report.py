#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".claude" / "skills" / "feishu-lineage" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import render_report  # noqa: E402


class MLabelTests(unittest.TestCase):
    def test_escapes_html_characters(self):
        value = render_report.mlabel(
            '</div><script>alert(1)</script> & "x" [a] {b}'
        )
        self.assertNotIn("<", value)
        self.assertNotIn(">", value)
        self.assertNotIn('"', value)
        self.assertIn("＜/div＞＜script＞", value)
        self.assertIn("＆", value)


class ReportXssTests(unittest.TestCase):
    def test_malicious_field_name_is_not_executable(self):
        analysis = json.loads(
            (ROOT / "tests" / "fixtures" / "analysis.json").read_text(
                encoding="utf-8"
            )
        )
        analysis["sheets"][0]["columns"][0]["name"] = (
            '</div><script>document.title="XSS-EXECUTED"</script>'
        )

        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            analysis_path = tmp / "analysis.json"
            analysis_path.write_text(
                json.dumps(analysis, ensure_ascii=False), encoding="utf-8"
            )
            out_path = tmp / "report.html"
            subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "render_report.py"),
                    "--analysis",
                    str(analysis_path),
                    "--explanations",
                    str(tmp / "missing-explanations.json"),
                    "--out",
                    str(out_path),
                    "--no-static",
                ],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            html = out_path.read_text(encoding="utf-8")
            self.assertNotIn("<script>document.title", html)
            self.assertNotIn("</div><script>", html)
            self.assertIn("＜/div＞＜script＞", html)


if __name__ == "__main__":
    unittest.main()

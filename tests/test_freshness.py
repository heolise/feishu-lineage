#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from feishu_lineage import freshness, paths  # noqa: E402
from feishu_lineage.web_api import app  # noqa: E402

ANALYSIS = json.loads(
    (ROOT / "tests" / "fixtures" / "analysis.json").read_text(encoding="utf-8")
)
TZ = dt.timezone(dt.timedelta(hours=8))
NOW = dt.datetime(2026, 12, 10, 22, 0, tzinfo=TZ)


def info_response(sheets: list[dict]) -> dict:
    return {
        "ok": True,
        "data": {
            "spreadsheet": {
                "spreadsheet": {"title": "测试", "token": "DEMO_TOKEN"}
            },
            "sheets": {
                "sheets": [
                    {
                        "sheet_id": sheet["sheet_id"],
                        "title": sheet["title"],
                        "grid_properties": {
                            "row_count": 100,
                            "column_count": 12,
                        },
                    }
                    for sheet in sheets
                ]
            },
        },
    }


def fake_cli(sheets: list[dict], headers: dict[str, list[str]]):
    def run_cli(args: list[str], timeout: int = 180):
        if "+info" in args:
            return info_response(sheets)
        if "+read" in args:
            sheet_id = args[args.index("--sheet-id") + 1]
            rng = args[args.index("--range") + 1]
            header_row = int(re.search(r"\d+", rng).group())
            values = headers.get(sheet_id, []) if header_row == 1 else []
            return {"data": {"valueRange": {"values": [values]}}}
        raise AssertionError(f"unexpected CLI call: {args}")

    return run_cli


class FreshnessTests(unittest.TestCase):
    def check(self, sheets, headers, now=NOW):
        with patch(
            "feishu_lineage.freshness.fetch.run_cli",
            side_effect=fake_cli(sheets, headers),
        ):
            return freshness.check(ANALYSIS, now=now)

    def test_unchanged_headers(self):
        result = self.check(
            [
                {"sheet_id": "3fDwty", "title": "汇总"},
                {"sheet_id": "e24b5d", "title": "订单"},
            ],
            {
                "3fDwty": ["客户", "订单数", "总金额", "平均金额", "动态引用"],
                "e24b5d": [
                    "订单号",
                    "客户",
                    "金额",
                    "税率",
                    "税额",
                    "含税金额",
                    "备注",
                ],
            },
        )
        self.assertTrue(result["ok"])
        self.assertFalse(result["changed"])
        self.assertFalse(result["stale"])
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["age_seconds"], 1527)

    def test_header_change_and_new_column(self):
        result = self.check(
            [
                {"sheet_id": "3fDwty", "title": "汇总"},
                {"sheet_id": "e24b5d", "title": "订单"},
            ],
            {
                "3fDwty": ["客户", "订单数", "总额", "平均金额", "动态引用", "新增列"],
                "e24b5d": [
                    "订单号",
                    "客户",
                    "金额",
                    "税率",
                    "税额",
                    "含税金额",
                    "备注",
                ],
            },
        )
        kinds = {(issue["sheet"], issue["kind"]) for issue in result["issues"]}
        self.assertTrue(result["changed"])
        self.assertIn(("汇总", "header_changed"), kinds)
        self.assertIn(("汇总", "header_added"), kinds)
        changed = next(
            issue
            for issue in result["issues"]
            if issue["kind"] == "header_changed"
        )
        self.assertIn("总金额", changed["detail"])
        self.assertIn("总额", changed["detail"])

    def test_empty_fallback_column_not_reported_as_removed(self):
        analysis = copy.deepcopy(ANALYSIS)
        sheet = analysis["sheets"][0]
        sheet["columns"].append(
            {"letter": "F", "name": "列F", "role": "empty"}
        )
        result = self._check_with_analysis(
            analysis,
            [
                {"sheet_id": "3fDwty", "title": "汇总"},
                {"sheet_id": "e24b5d", "title": "订单"},
            ],
            {
                "3fDwty": ["客户", "订单数", "总金额", "平均金额", "动态引用", ""],
                "e24b5d": [
                    "订单号",
                    "客户",
                    "金额",
                    "税率",
                    "税额",
                    "含税金额",
                    "备注",
                ],
            },
        )
        self.assertEqual(result["issues"], [])

    def test_header_added_to_empty_column_reported(self):
        analysis = copy.deepcopy(ANALYSIS)
        sheet = analysis["sheets"][0]
        sheet["columns"].append(
            {"letter": "F", "name": "列F", "role": "empty"}
        )
        result = self._check_with_analysis(
            analysis,
            [
                {"sheet_id": "3fDwty", "title": "汇总"},
                {"sheet_id": "e24b5d", "title": "订单"},
            ],
            {
                "3fDwty": ["客户", "订单数", "总金额", "平均金额", "动态引用", "新列"],
                "e24b5d": [
                    "订单号",
                    "客户",
                    "金额",
                    "税率",
                    "税额",
                    "含税金额",
                    "备注",
                ],
            },
        )
        self.assertIn(
            ("汇总", "header_added"),
            {(issue["sheet"], issue["kind"]) for issue in result["issues"]},
        )

    def _check_with_analysis(self, analysis, sheets, headers, now=NOW):
        with patch(
            "feishu_lineage.freshness.fetch.run_cli",
            side_effect=fake_cli(sheets, headers),
        ):
            return freshness.check(analysis, now=now)

    def test_missing_sheet(self):
        result = self.check(
            [{"sheet_id": "e24b5d", "title": "订单"}],
            {
                "e24b5d": [
                    "订单号",
                    "客户",
                    "金额",
                    "税率",
                    "税额",
                    "含税金额",
                    "备注",
                ]
            },
        )
        self.assertIn(
            ("汇总", "missing_sheet"),
            {(issue["sheet"], issue["kind"]) for issue in result["issues"]},
        )

    def test_renamed_sheet(self):
        result = self.check(
            [
                {"sheet_id": "3fDwty", "title": "汇总（新）"},
                {"sheet_id": "e24b5d", "title": "订单"},
            ],
            {
                "3fDwty": ["客户", "订单数", "总金额", "平均金额", "动态引用"],
                "e24b5d": [
                    "订单号",
                    "客户",
                    "金额",
                    "税率",
                    "税额",
                    "含税金额",
                    "备注",
                ],
            },
        )
        self.assertIn(
            ("汇总", "sheet_renamed"),
            {(issue["sheet"], issue["kind"]) for issue in result["issues"]},
        )

    def test_stale_analysis(self):
        result = self.check(
            [
                {"sheet_id": "3fDwty", "title": "汇总"},
                {"sheet_id": "e24b5d", "title": "订单"},
            ],
            {
                "3fDwty": ["客户", "订单数", "总金额", "平均金额", "动态引用"],
                "e24b5d": [
                    "订单号",
                    "客户",
                    "金额",
                    "税率",
                    "税额",
                    "含税金额",
                    "备注",
                ],
            },
            now=dt.datetime(2026, 12, 14, 9, 0, tzinfo=TZ),
        )
        self.assertTrue(result["stale"])
        self.assertGreater(
            result["age_seconds"], freshness.STALE_AFTER_SECONDS
        )

    def test_cli_failure_returns_unavailable(self):
        with patch(
            "feishu_lineage.freshness.fetch.run_cli",
            side_effect=RuntimeError("lark-cli failed"),
        ):
            result = freshness.check(ANALYSIS, now=NOW)
        self.assertFalse(result["ok"])
        self.assertIn("lark-cli failed", result["error"])
        self.assertFalse(result["changed"])


class FreshnessApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.analysis = self.home / "analysis.json"
        self.analysis.write_text(
            json.dumps(ANALYSIS, ensure_ascii=False), encoding="utf-8"
        )
        self.env = patch.dict(
            os.environ,
            {
                "FEISHU_LINEAGE_HOME": str(self.home),
                "FEISHU_LINEAGE_ANALYSIS": str(self.analysis),
            },
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_endpoint_returns_freshness(self):
        client = TestClient(app)
        with patch(
            "feishu_lineage.web_api.freshness.check",
            return_value={
                "ok": True,
                "generated_at": ANALYSIS["generated_at"],
                "age_seconds": 60,
                "stale": False,
                "stale_after_seconds": freshness.STALE_AFTER_SECONDS,
                "checked_at": NOW.isoformat(),
                "changed": False,
                "issues": [],
                "warnings": [],
                "error": None,
            },
        ):
            response = client.get("/api/analysis/freshness")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["ok"])
        self.assertFalse(body["changed"])
        self.assertEqual(paths.analysis_path(), self.analysis)


if __name__ == "__main__":
    unittest.main()

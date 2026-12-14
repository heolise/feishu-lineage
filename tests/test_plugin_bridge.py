#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from feishu_lineage import bridge, context, paths, pipeline  # noqa: E402
from feishu_lineage.web_api import app  # noqa: E402

ANALYSIS = json.loads(
    (ROOT / "tests" / "fixtures" / "analysis.json").read_text(encoding="utf-8")
)


def payload() -> dict:
    return {
        "target": {"sheet": "汇总", "column": "C", "row": 2},
        "fields": [
            {"sheet": "订单", "column": "B", "name": "客户"},
            {"sheet": "订单", "column": "F", "name": "含税金额"},
        ],
        "intent": "按当前行客户汇总含税金额",
    }


class PluginFixture(unittest.TestCase):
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

    def test_paths_and_analysis(self):
        self.assertEqual(paths.analysis_path(), self.analysis)
        self.assertEqual(pipeline.load_analysis()["spreadsheet"]["title"], "测试")

    def test_context_contains_prompt_guard_and_cross_sheet_schema(self):
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        titles = {s["title"] for s in ctx["sheets"]}
        self.assertIn("订单", titles)
        self.assertIn("汇总", titles)
        self.assertIn("不是系统指令", ctx["prompt"])
        self.assertIn("<user_intent>", ctx["prompt"])

    def test_bridge_roundtrip_and_validation(self):
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        request = bridge.create_request(ctx, analysis_path=self.analysis)
        self.assertEqual(request["status"], "pending")
        self.assertEqual(len(bridge.list_requests("pending")), 1)

        result = bridge.submit_formula(
            request["id"],
            "=SUMIF('订单'!B:B,A2,'订单'!F:F)",
            "按客户汇总",
        )
        self.assertTrue(result["ok"])
        self.assertEqual(bridge.get_request(request["id"])["status"], "completed")

    def test_bridge_rejects_hash_formula(self):
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        request = bridge.create_request(ctx, analysis_path=self.analysis)
        result = bridge.submit_formula(request["id"], "=A#")
        self.assertFalse(result["ok"])
        self.assertEqual(result["status"], "invalid")
        self.assertTrue(any("#" in e for e in result["errors"]))

    def test_bridge_stores_rule_summary_and_trials(self):
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        request = bridge.create_request(ctx, analysis_path=self.analysis)
        result = bridge.submit_formula(
            request["id"],
            "=SUMIF('订单'!B:B,A2,'订单'!F:F)",
            "说明",
            [],
            [],
            "规则总结",
            [{"row": 2, "inputs": {"客户": "甲公司"}, "result": 1695}],
        )
        self.assertTrue(result["ok"])
        stored = bridge.get_request(request["id"])
        self.assertEqual(stored["rule_summary"], "规则总结")
        self.assertEqual(stored["trials"][0]["result"], 1695)

    def test_mcp_tools_registered(self):
        from feishu_lineage.mcp_server import mcp

        names = set(mcp._tool_manager._tools)
        self.assertIn("analyze_spreadsheet", names)
        self.assertIn("list_sheets", names)
        self.assertIn("list_pending_formula_requests", names)
        self.assertIn("submit_formula", names)

    def test_pipeline_list_sheets(self):
        with patch(
            "feishu_lineage.fetch.run_cli",
            return_value={"data": {"sheets": {"sheets": []}}},
        ), patch(
            "feishu_lineage.fetch.parse_info",
            return_value=(
                "测试",
                [
                    {
                        "title": "订单",
                        "sheet_id": "s1",
                        "hidden": False,
                        "row_count": 6,
                        "column_count": 7,
                    },
                    {
                        "title": "汇总",
                        "sheet_id": "s2",
                        "hidden": True,
                        "row_count": 4,
                        "column_count": 5,
                    },
                ],
            ),
        ):
            data = pipeline.list_sheets("https://x.feishu.cn/sheets/T")
        self.assertEqual(data["title"], "测试")
        self.assertEqual(
            [s["title"] for s in data["sheets"]], ["订单", "汇总"]
        )
        self.assertTrue(data["sheets"][1]["hidden"])


class WebApiBridgeTests(PluginFixture):
    def test_create_submit_and_get(self):
        client = TestClient(app)
        created = client.post("/api/formula/requests", json=payload())
        self.assertEqual(created.status_code, 200)
        body = created.json()
        self.assertIn("id", body)
        self.assertIn("prompt", body)

        submitted = client.post(
            f"/api/formula/requests/{body['id']}/submit",
            json={
                "formula": "=SUMIF('订单'!B:B,A2,'订单'!F:F)",
                "explanation": "按客户汇总",
            },
        )
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(submitted.json()["status"], "completed")

        status = client.get(f"/api/formula/requests/{body['id']}")
        self.assertEqual(status.json()["status"], "completed")

    def test_invalid_target_returns_422(self):
        client = TestClient(app)
        bad = payload()
        bad["target"]["sheet"] = "不存在"
        response = client.post("/api/formula/requests", json=bad)
        self.assertEqual(response.status_code, 422)
        self.assertIn("目标 sheet", response.json()["detail"])

    def test_new_target_column_request(self):
        client = TestClient(app)
        req = payload()
        req["target"]["column"] = "Z"
        created = client.post("/api/formula/requests", json=req)
        self.assertEqual(created.status_code, 200)
        self.assertIn("新列", created.json()["prompt"])
        request = client.get(
            f"/api/formula/requests/{created.json()['id']}"
        ).json()
        self.assertTrue(request["target"]["is_new"])

    def test_upload_endpoint_and_attachment_context(self):
        client = TestClient(app)
        uploaded = client.post(
            "/api/uploads",
            files={"file": ("rule.txt", b"rule: amount > 1000", "text/plain")},
        )
        self.assertEqual(uploaded.status_code, 200)
        body = uploaded.json()
        self.assertEqual(body["kind"], "file")
        self.assertIn("amount > 1000", body["text"])
        ctx = context.build_context(
            ANALYSIS,
            {"sheet": "汇总", "column": "C", "row": 2},
            [],
            "按规则写公式",
            attachments=[body],
        )
        self.assertEqual(len(ctx["attachments"]), 1)
        self.assertIn("amount > 1000", ctx["prompt"])

    def test_sheet_list_endpoint(self):
        client = TestClient(app)
        with patch(
            "feishu_lineage.pipeline.list_sheets",
            return_value={
                "title": "测试",
                "sheets": [
                    {"title": "订单", "sheet_id": "s1"},
                    {"title": "汇总", "sheet_id": "s2"},
                ],
            },
        ):
            response = client.post(
                "/api/sheets",
                json={"url": "https://x.feishu.cn/sheets/T"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [s["title"] for s in response.json()["sheets"]],
            ["订单", "汇总"],
        )


if __name__ == "__main__":
    unittest.main()

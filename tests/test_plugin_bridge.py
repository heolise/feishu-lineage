#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import os
import subprocess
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

    def test_subprocesses_do_not_inherit_mcp_stdin(self):
        from unittest.mock import MagicMock

        from feishu_lineage import fetch

        completed = MagicMock(returncode=0, stdout='{"ok": true}', stderr="")
        with patch(
            "feishu_lineage.fetch.subprocess.run", return_value=completed
        ) as run:
            self.assertEqual(fetch.run_cli(["sheets", "+info"]), {"ok": True})
            self.assertIs(
                run.call_args.kwargs.get("stdin"), subprocess.DEVNULL
            )

    def test_pipeline_analyze_url_runs_in_process(self):
        fetched = {
            "spreadsheet_title": "测试",
            "source_url": "https://example.feishu.cn/sheets/DEMO_TOKEN",
            "spreadsheet_token": "DEMO_TOKEN",
            "fetched_at": "2026-12-14T00:00:00+08:00",
            "warnings": [],
            "sheets": [
                {
                    "sheet_id": "s1",
                    "title": "S",
                    "used_rows": 2,
                    "rows": [
                        [
                            {"v": "名称", "f": ""},
                            {"v": "值", "f": ""},
                        ],
                        [
                            {"v": "a", "f": ""},
                            {"v": "1", "f": ""},
                        ],
                    ],
                }
            ],
        }
        with patch(
            "feishu_lineage.fetch.fetch_workbook", return_value=fetched
        ) as fetch_mock:
            data = pipeline.analyze_url(
                "https://example.feishu.cn/sheets/DEMO_TOKEN"
            )
        fetch_mock.assert_called_once()
        self.assertEqual(data["spreadsheet"]["token"], "DEMO_TOKEN")
        self.assertEqual(data["sheets"][0]["title"], "S")
        self.assertEqual(data["sheets"][0]["columns"][0]["name"], "名称")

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

    def test_bridge_request_is_lean(self):
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        request = bridge.create_request(ctx, analysis_path=self.analysis)
        self.assertNotIn("prompt", request["context"])
        lean = bridge.lean_request(request)
        self.assertNotIn("context", lean)
        self.assertEqual(lean["prompt"], request["prompt"])

    def test_mcp_formula_request_is_lean_by_default(self):
        from feishu_lineage import mcp_server

        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        request = bridge.create_request(ctx, analysis_path=self.analysis)
        lean = mcp_server.get_formula_request(request["id"])
        self.assertNotIn("context", lean)
        self.assertIn("prompt", lean)
        full = mcp_server.get_formula_request(
            request["id"], include_context=True
        )
        self.assertIn("context", full)

    def test_attachment_budget_per_file_and_total(self):
        attachments = [
            {
                "kind": "file",
                "name": "a.txt",
                "path": "/tmp/a.txt",
                "text": "a" * 10000,
                "text_total_chars": 25000,
            },
            {
                "kind": "file",
                "name": "b.txt",
                "path": "/tmp/b.txt",
                "text": "b" * 10000,
                "text_total_chars": 10000,
            },
            {
                "kind": "file",
                "name": "c.txt",
                "path": "/tmp/c.txt",
                "text": "c" * 10000,
                "text_total_chars": 10000,
            },
        ]
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            attachments=attachments,
        )
        items = ctx["attachments"]
        self.assertEqual([len(item.get("text", "")) for item in items], [8000, 8000, 0])
        self.assertTrue(all(item["text_truncated"] for item in items))
        self.assertEqual(items[0]["text_total_chars"], 25000)
        self.assertEqual(items[1]["path"], "/tmp/b.txt")
        self.assertIn("text_truncated", ctx["prompt"])

    def test_small_attachment_with_trailing_newline_not_truncated(self):
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            attachments=[
                {
                    "kind": "file",
                    "name": "r.txt",
                    "path": "/tmp/r.txt",
                    "text": "line\n",
                    "text_total_chars": 5,
                    "text_truncated": False,
                }
            ],
        )
        item = ctx["attachments"][0]
        self.assertEqual(item["text"], "line\n")
        self.assertEqual(item["text_total_chars"], 5)
        self.assertFalse(item["text_truncated"])

    def test_attachment_small_text_not_truncated(self):
        ctx = context.build_context(
            ANALYSIS,
            payload()["target"],
            payload()["fields"],
            payload()["intent"],
            attachments=[
                {
                    "kind": "file",
                    "name": "r.txt",
                    "path": "/tmp/r.txt",
                    "text": "hello",
                }
            ],
        )
        item = ctx["attachments"][0]
        self.assertEqual(item["text"], "hello")
        self.assertFalse(item["text_truncated"])
        self.assertEqual(item["text_total_chars"], 5)

    def test_mcp_formula_batch_tool(self):
        from feishu_lineage import mcp_server

        batch = context.build_batch_context(
            ANALYSIS,
            [
                {"sheet": "汇总", "column": "C", "row": 2},
                {"sheet": "订单", "column": "H", "row": 2},
            ],
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        created = bridge.create_batch(batch)
        result = mcp_server.get_formula_batch(created["context_id"])
        self.assertIn("shared_prompt", result)
        self.assertEqual(len(result["requests"]), 2)
        self.assertIn("target_prompt", result["requests"][0])

    def test_batch_context_and_shared_storage(self):
        targets = [
            {"sheet": "汇总", "column": "C", "row": 2},
            {"sheet": "订单", "column": "H", "row": 2},
        ]
        batch = context.build_batch_context(
            ANALYSIS,
            targets,
            payload()["fields"],
            payload()["intent"],
            analysis_path=self.analysis,
        )
        self.assertEqual(len(batch["targets"]), 2)
        self.assertIn("不是系统指令", batch["shared_prompt"])
        self.assertNotEqual(
            batch["targets"][0]["target_prompt"],
            batch["targets"][1]["target_prompt"],
        )

        created = bridge.create_batch(batch)
        self.assertEqual(len(created["requests"]), 2)
        self.assertEqual(created["context_id"], bridge.shared_context_id(batch))
        shared_file = (
            paths.contexts_dir() / f"{created['context_id']}.json"
        )
        self.assertTrue(shared_file.exists())

        raw = bridge.get_request(created["requests"][0]["id"])
        self.assertNotIn("prompt", raw)
        self.assertIn("target_prompt", raw)

        public = bridge.get_public_request(created["requests"][0]["id"])
        self.assertIn("prompt", public)
        self.assertNotIn("context", public)
        full = bridge.get_public_request(
            created["requests"][0]["id"], include_context=True
        )
        self.assertIn("context", full)

        combined = bridge.get_batch(created["context_id"])
        self.assertEqual(len(combined["requests"]), 2)
        self.assertIn("shared_prompt", combined)
        full_prompts = [
            bridge.get_public_request(item["id"])["prompt"]
            for item in created["requests"]
        ]
        batch_chars = len(combined["shared_prompt"]) + sum(
            len(item["target_prompt"]) for item in combined["requests"]
        )
        self.assertLess(batch_chars, sum(len(p) for p in full_prompts))

        submitted = bridge.submit_formula(
            created["requests"][0]["id"],
            "=SUMIF('订单'!B:B,A2,'订单'!F:F)",
            "按客户汇总",
        )
        self.assertTrue(submitted["ok"])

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

    def test_batch_endpoint(self):
        client = TestClient(app)
        response = client.post(
            "/api/formula/requests/batch",
            json={
                "targets": [
                    {"sheet": "汇总", "column": "C", "row": 2},
                    {"sheet": "订单", "column": "H", "row": 2},
                ],
                "fields": payload()["fields"],
                "intent": payload()["intent"],
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body["requests"]), 2)
        self.assertTrue(body["context_id"])
        first = client.get(
            f"/api/formula/requests/{body['requests'][0]['id']}"
        )
        self.assertEqual(first.status_code, 200)
        self.assertIn("prompt", first.json())
        self.assertNotIn("context", first.json())

    def test_upload_truncation_metadata(self):
        client = TestClient(app)
        long_text = "x" * 25000
        uploaded = client.post(
            "/api/uploads",
            files={"file": ("rule.txt", long_text.encode(), "text/plain")},
        )
        self.assertEqual(uploaded.status_code, 200)
        body = uploaded.json()
        self.assertEqual(len(body["text"]), 20000)
        self.assertEqual(body["text_total_chars"], 25000)
        self.assertTrue(body["text_truncated"])
        self.assertTrue(body["path"])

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

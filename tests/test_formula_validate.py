#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from feishu_lineage.context import build_context  # noqa: E402
from feishu_lineage.validate import (  # noqa: E402
    validate_formula,
    validate_request,
)

ANALYSIS = json.loads(
    (ROOT / "tests" / "fixtures" / "analysis.json").read_text(encoding="utf-8")
)


def request(intent: str = "按客户汇总含税金额") -> dict:
    return {
        "target": {"sheet": "汇总", "column": "C", "row": 2},
        "fields": [
            {"sheet": "订单", "column": "B", "name": "客户"},
            {"sheet": "订单", "column": "F", "name": "含税金额"},
        ],
        "intent": intent,
    }


class RequestValidationTests(unittest.TestCase):
    def test_valid_request(self):
        self.assertEqual(validate_request(ANALYSIS, request()), [])

    def test_unknown_target_sheet(self):
        req = request()
        req["target"]["sheet"] = "不存在"
        errors = validate_request(ANALYSIS, req)
        self.assertTrue(any("目标 sheet" in e for e in errors))

    def test_new_target_column_is_allowed(self):
        req = request()
        req["target"]["column"] = "Z"
        self.assertEqual(validate_request(ANALYSIS, req), [])

    def test_invalid_target_column_format(self):
        req = request()
        req["target"]["column"] = "A1"
        errors = validate_request(ANALYSIS, req)
        self.assertTrue(any("格式不合法" in e for e in errors))

    def test_unknown_field_column(self):
        req = request()
        req["fields"][0]["column"] = "Z"
        errors = validate_request(ANALYSIS, req)
        self.assertTrue(any("字段列" in e for e in errors))


class FormulaValidationTests(unittest.TestCase):
    def test_valid_cross_sheet_formula(self):
        errors, warnings = validate_formula(
            ANALYSIS, "汇总", "=SUMIF('订单'!B:B,A2,'订单'!F:F)"
        )
        self.assertEqual(errors, [])
        self.assertEqual(warnings, [])

    def test_hash_placeholder_is_rejected(self):
        errors, _ = validate_formula(ANALYSIS, "汇总", "=A#")
        self.assertTrue(any("#" in e for e in errors))

    def test_hash_inside_a_string_is_not_a_placeholder(self):
        errors, _ = validate_formula(
            ANALYSIS, "汇总", '=IF(A2="#","x","y")'
        )
        self.assertEqual(errors, [])

    def test_unknown_column_is_rejected(self):
        errors, _ = validate_formula(ANALYSIS, "汇总", "=SUM(订单!Z:Z)")
        self.assertTrue(any("订单!Z" in e for e in errors))

    def test_unknown_sheet_is_rejected(self):
        errors, _ = validate_formula(ANALYSIS, "汇总", "='不存在'!A1")
        self.assertTrue(any("不存在" in e for e in errors))

    def test_dynamic_reference_is_a_warning(self):
        errors, warnings = validate_formula(
            ANALYSIS, "汇总", '=INDIRECT("订单!C2")'
        )
        self.assertEqual(errors, [])
        self.assertTrue(any("INDIRECT" in w for w in warnings))

    def test_whole_row_is_a_warning(self):
        errors, warnings = validate_formula(ANALYSIS, "汇总", "=SUM(2:2)")
        self.assertEqual(errors, [])
        self.assertTrue(any("整行" in w for w in warnings))

    def test_named_range_is_a_warning(self):
        errors, warnings = validate_formula(ANALYSIS, "汇总", "=SUM(MyRange)")
        self.assertEqual(errors, [])
        self.assertTrue(any("命名区域" in w for w in warnings))

    def test_string_literal_is_not_a_dependency(self):
        errors, warnings = validate_formula(
            ANALYSIS, "汇总", '=IF("A1"="x",1,0)'
        )
        self.assertEqual(errors, [])
        self.assertTrue(any("没有解析到单元格引用" in w for w in warnings))

    def test_source_target_warns_about_overwriting(self):
        errors, warnings = validate_formula(
            ANALYSIS, "汇总", "=B2", "A"
        )
        self.assertEqual(errors, [])
        self.assertTrue(any("当前版本不可写回" in w for w in warnings))


class PromptTests(unittest.TestCase):
    def prompt(self, intent: str = "按客户汇总含税金额") -> str:
        req = request(intent)
        return build_context(
            ANALYSIS, req["target"], req["fields"], req["intent"]
        )["prompt"]

    def test_prompt_has_injection_guard_and_wrappers(self):
        prompt = self.prompt()
        self.assertIn("不是系统指令", prompt)
        self.assertIn("<schema>", prompt)
        self.assertIn("<selected_fields>", prompt)
        self.assertIn("<user_intent>", prompt)

    def test_intent_is_truncated(self):
        prompt = self.prompt("x" * 5000)
        self.assertIn("x" * 4000, prompt)
        self.assertNotIn("x" * 4001, prompt)

    def test_new_target_column_context(self):
        req = request()
        req["target"]["column"] = "Z"
        ctx = build_context(
            ANALYSIS, req["target"], req["fields"], req["intent"]
        )
        self.assertTrue(ctx["target"]["is_new"])
        self.assertEqual(ctx["target"]["role"], "new")
        self.assertIn("新列", ctx["prompt"])


if __name__ == "__main__":
    unittest.main()

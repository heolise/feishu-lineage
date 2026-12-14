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

from feishu_lineage import write  # noqa: E402

ANALYSIS = json.loads(
    (ROOT / "tests" / "fixtures" / "analysis.json").read_text(encoding="utf-8")
)


class ShiftFormulaTests(unittest.TestCase):
    def test_relative_refs_shift(self):
        self.assertEqual(
            write.shift_formula("=C2*D2", 2, 5), "=C5*D5"
        )

    def test_absolute_refs_stay(self):
        self.assertEqual(
            write.shift_formula("=$C$2+$D2+E$2", 2, 5),
            "=$C$2+$D5+E$2",
        )

    def test_string_literal_stays(self):
        self.assertEqual(
            write.shift_formula('=IF(A2="A1",A2,0)', 2, 4),
            '=IF(A4="A1",A4,0)',
        )

    def test_cross_sheet_ref_shifts(self):
        self.assertEqual(
            write.shift_formula("=SUMIF('订单'!B2:B9,A2,'订单'!F2:F9)", 2, 3),
            "=SUMIF('订单'!B3:B10,A3,'订单'!F3:F10)",
        )

    def test_function_name_is_not_a_cell_ref(self):
        self.assertEqual(
            write.shift_formula("=LOG10(A2)", 2, 5),
            "=LOG10(A5)",
        )

    def test_sheet_name_is_not_a_cell_ref(self):
        self.assertEqual(
            write.shift_formula("='Q1'!A2+'FY24'!B2", 2, 5),
            "='Q1'!A5+'FY24'!B5",
        )


class WriteSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = patch.dict(
            os.environ,
            {
                "FEISHU_LINEAGE_HOME": str(self.home),
                "FEISHU_LINEAGE_ANALYSIS": str(
                    ROOT / "tests" / "fixtures" / "analysis.json"
                ),
            },
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def test_empty_header_can_be_created(self):
        with patch.object(
            write, "_read_range", return_value=[{"formula": "", "value": ""}]
        ):
            result = write.check_target(
                ANALYSIS, {"sheet": "汇总", "column": "Z"}
            )
        self.assertTrue(result["can_write"])
        self.assertTrue(result["needs_header"])
        self.assertEqual(result["header"], "")

    def test_source_column_is_blocked(self):
        with patch.object(
            write, "_read_range", return_value=[{"formula": "", "value": "客户"}]
        ):
            result = write.check_target(
                ANALYSIS, {"sheet": "汇总", "column": "A"}
            )
        self.assertFalse(result["can_write"])
        self.assertIn("人工数据", result["error"])

    def test_formula_column_blocked_for_mvp(self):
        with patch.object(
            write, "_read_range", return_value=[{"formula": "", "value": "总金额"}]
        ), patch.object(write.preview, "data_range", return_value=(2, 4)):
            result = write.check_target(
                ANALYSIS, {"sheet": "汇总", "column": "C"}
            )
        self.assertFalse(result["can_write"])
        self.assertIn("新列/空列", result["error"])

    def test_plan_and_apply(self):
        state = {"header": False, "formula": False}

        def fake_read(analysis, sheet, rng):
            if rng == "Z1":
                return [
                    {
                        "formula": "",
                        "value": "新列" if state["header"] else "",
                    }
                ]
            if rng == "Z2:Z3":
                if state["formula"]:
                    return [
                        {"formula": "=A2+1", "value": "101"},
                        {"formula": "=A3+1", "value": "102"},
                    ]
                return [
                    {"formula": "", "value": ""},
                    {"formula": "", "value": ""},
                ]
            return []

        def fake_write(analysis, sheet, rng, values):
            if rng == "Z1":
                state["header"] = True
            if rng == "Z2:Z3":
                state["formula"] = True
            return {}

        with patch.object(write, "_read_range", side_effect=fake_read), patch.object(
            write, "_write_range", side_effect=fake_write
        ), patch.object(write.preview, "data_range", return_value=(2, 3)):
            plan = write.build_plan(
                ANALYSIS,
                {"sheet": "汇总", "column": "Z"},
                "=A2+1",
                2,
                2,
                3,
                header="新列",
            )
            self.assertTrue(plan["ok"])
            self.assertEqual(plan["range"]["count"], 2)
            self.assertTrue(plan["token"])
            result = write.apply_plan(
                plan["plan_id"],
                plan["token"],
                confirmed=True,
                confirmation="汇总!Z",
            )
        self.assertTrue(result["ok"])
        self.assertTrue(result["readback_ok"])

    def test_apply_requires_confirmation(self):
        with self.assertRaises(write.WriteError):
            write.apply_plan(
                "missing", "token", confirmed=False, confirmation="x"
            )

    def test_plan_token_binds_target_and_range(self):
        plan = {
            "id": "p1",
            "expires_at": 9999999999,
            "target": {"sheet": "汇总", "column": "C", "header": "总金额"},
            "needs_header": False,
            "old_header": "总金额",
            "header_row": 1,
            "role": "formula",
            "formula_row": 2,
            "start_row": 2,
            "end_row": 3,
            "formula_template": "=A2+1",
            "cells": [{"row": 2, "new_formula": "=A2+1"}],
        }
        first = write._plan_token(plan)
        changed = json.loads(json.dumps(plan))
        changed["target"]["column"] = "E"
        changed["end_row"] = 4
        self.assertNotEqual(first, write._plan_token(changed))

    def test_undo_after_apply(self):
        state = {"header": False, "formula": False}

        def fake_read(analysis, sheet, rng):
            if rng == "Z1":
                return [
                    {
                        "formula": "",
                        "value": "新列" if state["header"] else "",
                    }
                ]
            if rng == "Z2:Z2":
                return [
                    {
                        "formula": "=A2+1" if state["formula"] else "",
                        "value": "101" if state["formula"] else "",
                    }
                ]
            return []

        def fake_write(analysis, sheet, rng, values):
            if rng == "Z1":
                state["header"] = values[0][0] == "新列"
            if rng == "Z2:Z2":
                cell = values[0][0]
                state["formula"] = (
                    isinstance(cell, dict) and cell.get("text") == "=A2+1"
                )
            return {}

        with patch.object(write, "_read_range", side_effect=fake_read), patch.object(
            write, "_write_range", side_effect=fake_write
        ), patch.object(write.preview, "data_range", return_value=(2, 2)):
            plan = write.build_plan(
                ANALYSIS,
                {"sheet": "汇总", "column": "Z"},
                "=A2+1",
                2,
                2,
                2,
                header="新列",
            )
            self.assertTrue(
                write.apply_plan(
                    plan["plan_id"],
                    plan["token"],
                    True,
                    "汇总!Z",
                )["ok"]
            )
            backup = write.get_backup(plan["plan_id"], plan["token"])
            self.assertTrue(backup["ok"])
            history = write.list_history()
            self.assertTrue(
                any(item["plan_id"] == plan["plan_id"] for item in history)
            )
            csv_bytes, _, _ = write.backup_bytes(
                plan["plan_id"], plan["token"], "csv"
            )
            self.assertIn("新列".encode("utf-8"), csv_bytes)
            xlsx_bytes, _, _ = write.backup_bytes(
                plan["plan_id"], plan["token"], "xlsx"
            )
            self.assertTrue(xlsx_bytes.startswith(b"PK"))
            undone = write.undo_plan(
                plan["plan_id"], plan["token"], True
            )
        self.assertTrue(undone["ok"])
        self.assertFalse(state["header"])
        self.assertFalse(state["formula"])

    def test_new_column_header_plan(self):
        written = {"header": False, "formula": False}

        def fake_read(analysis, sheet, rng):
            if rng == "Z1":
                if written["header"]:
                    return [{"formula": "", "value": "新列"}]
                return [{"formula": "", "value": ""}]
            if rng == "Z2:Z2":
                if written["formula"]:
                    return [{"formula": "=A2+1", "value": "101"}]
                return [{"formula": "", "value": ""}]
            return []

        def fake_write(analysis, sheet, rng, values):
            if rng == "Z1":
                written["header"] = True
            if rng == "Z2:Z2":
                written["formula"] = True
            return {}

        with patch.object(write, "_read_range", side_effect=fake_read), patch.object(
            write, "_write_range", side_effect=fake_write
        ):
            plan = write.build_plan(
                ANALYSIS,
                {"sheet": "汇总", "column": "Z"},
                "=A2+1",
                2,
                2,
                2,
                header="新列",
            )
            self.assertTrue(plan["needs_header"])
            self.assertEqual(plan["target"]["header"], "新列")
            result = write.apply_plan(
                plan["plan_id"],
                plan["token"],
                confirmed=True,
                confirmation="汇总!Z",
            )
        self.assertTrue(result["ok"])
        self.assertTrue(result["header_created"])


if __name__ == "__main__":
    unittest.main()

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

from feishu_lineage import preview  # noqa: E402


def cell(value):
    return {"v": value} if value != "" else None


class PreviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.env = patch.dict(
            os.environ, {"FEISHU_LINEAGE_HOME": str(self.home)}
        )
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def write_fetched(self, title: str, rows: list[list]) -> None:
        data = {
            "sheets": [
                {
                    "title": title,
                    "rows": [
                        [cell(value) for value in row] for row in rows
                    ],
                }
            ]
        }
        (self.home / "fetched.json").write_text(
            json.dumps(data, ensure_ascii=False), encoding="utf-8"
        )

    def analysis(self, letters: list[tuple[str, str, str]]) -> dict:
        return {
            "sheets": [
                {
                    "title": "大表",
                    "header_row": 1,
                    "columns": [
                        {"letter": letter, "name": name, "role": role}
                        for letter, name, role in letters
                    ],
                }
            ]
        }

    def test_large_sheet_is_row_and_column_capped(self):
        letters = [
            (chr(65 + i), f"H{i + 1}", "source") for i in range(10)
        ]
        rows = [["H1", "H2", "H3", "H4", "H5", "H6", "H7", "H8", "H9", "H10"]]
        for i in range(2, 101):
            rows.append([f"v{i}"] * 10)
        self.write_fetched("大表", rows)

        result = preview.classify_sheet(self.analysis(letters), "大表")

        self.assertEqual([c["letter"] for c in result["columns"]], list("ABCDEFGH"))
        self.assertEqual(result["total_columns"], 10)
        self.assertEqual(result["row_count"], 100)
        self.assertEqual(len(result["rows"]), preview.PREVIEW_MAX_ROWS)
        self.assertEqual(result["omitted"], 80)
        self.assertEqual(result["head_count"], preview.PREVIEW_HEAD_ROWS)
        self.assertEqual(result["rows"][0]["row"], 1)
        self.assertEqual(result["rows"][11]["row"], 12)
        self.assertEqual(result["rows"][12]["row"], 93)
        self.assertEqual(result["rows"][-1]["row"], 100)
        self.assertEqual(len(result["rows"][0]["cells"]), 8)
        self.assertEqual(result["data_start_row"], 2)
        self.assertEqual(result["data_end_row"], 100)

    def test_small_sheet_and_empty_columns_are_hidden(self):
        analysis = self.analysis(
            [
                ("A", "甲", "source"),
                ("B", "列B", "empty"),
                ("C", "丙", "source"),
            ]
        )
        self.write_fetched(
            "大表",
            [
                ["甲", "", "丙"],
                ["a1", "", "c1"],
                ["a2", "", "c2"],
            ],
        )

        result = preview.classify_sheet(analysis, "大表")

        self.assertEqual([c["letter"] for c in result["columns"]], ["A", "C"])
        self.assertEqual(len(result["rows"]), 3)
        self.assertEqual(result["omitted"], 0)
        self.assertEqual(result["head_count"], 0)
        self.assertEqual(result["rows"][1]["cells"][0]["value"], "a1")
        self.assertEqual(result["rows"][1]["cells"][1]["value"], "c1")


if __name__ == "__main__":
    unittest.main()

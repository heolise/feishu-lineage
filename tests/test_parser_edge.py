#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / ".claude" / "skills" / "feishu-lineage" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import analyze_lineage  # noqa: E402

DATA = json.loads(
    (ROOT / "tests" / "fixtures" / "parser_edge_fetched.json").read_text(
        encoding="utf-8"
    )
)
TITLES = [s["title"] for s in DATA["sheets"]]
SUMMARY_SHEET = next(s for s in DATA["sheets"] if s["title"] == "汇总")
RESULT = analyze_lineage.analyze_sheet(SUMMARY_SHEET, TITLES, None, 0.8, 50)


def column(letter: str) -> dict:
    return next(c for c in RESULT["columns"] if c["letter"] == letter)


def deps(letter: str) -> set[tuple[str, str]]:
    return {(d["sheet"], d["column"]) for d in column(letter)["dependencies"]}


def unresolved(letter: str) -> list[dict]:
    return [
        u
        for p in column(letter)["patterns"]
        for u in (p.get("unresolved") or [])
    ]


class ParserEdgeTests(unittest.TestCase):
    def test_quoted_sheet_with_space(self):
        self.assertEqual(deps("B"), {("订单 明细", "B")})

    def test_string_literal_a1_is_not_a_dependency(self):
        self.assertEqual(deps("C"), {("汇总", "A")})
        self.assertEqual(deps("N"), set())

    def test_dynamic_reference_has_no_static_deps(self):
        self.assertEqual(deps("D"), set())
        pattern = column("D")["patterns"][0]
        self.assertTrue(pattern["dynamic"])

    def test_importrange_is_external(self):
        self.assertEqual(deps("E"), set())
        external = column("E")["patterns"][0]["external"]
        self.assertEqual(external[0]["url"], "https://example.feishu.cn/sheets/EXT")
        self.assertEqual(external[0]["columns"], ["A", "B"])

    def test_cycle_detected(self):
        cycles = analyze_lineage.find_cycles(RESULT["edges"])
        self.assertTrue(
            any("汇总!F" in cycle and "汇总!G" in cycle for cycle in cycles)
        )

    def test_named_range_is_precise(self):
        raws = [u.get("raw") for u in unresolved("H")]
        self.assertIn("MyRange", raws)
        self.assertTrue(any("命名区域" in (u.get("reason") or "") for u in unresolved("H")))

    def test_whole_column(self):
        self.assertEqual(deps("I"), {("订单 明细", "C")})

    def test_whole_row_is_precise(self):
        raws = [u.get("raw") for u in unresolved("J")]
        self.assertIn("2:2", raws)
        self.assertTrue(any("整行" in (u.get("reason") or "") for u in unresolved("J")))

    def test_array_formula(self):
        self.assertEqual(deps("K"), {("订单 明细", "B")})

    def test_vlookup_refs(self):
        self.assertEqual(
            deps("L"),
            {
                ("汇总", "A"),
                ("订单 明细", "A"),
                ("订单 明细", "B"),
            },
        )

    def test_apostrophe_sheet_name(self):
        self.assertEqual(deps("M"), {("Bob's 表", "A")})

    def test_constant_only_column_is_flagged(self):
        self.assertTrue(
            any("命名区域或常量" in w for w in RESULT["warnings"] if "N 列" in w)
        )


if __name__ == "__main__":
    unittest.main()

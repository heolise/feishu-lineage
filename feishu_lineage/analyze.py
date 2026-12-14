#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Analyze fetched Feishu spreadsheet cells and build column-level lineage.

Input:  fetched.json produced by feishu_lineage.fetch
Output: analysis.json consumed by the CLI / Web UI / MCP server

Usage:
  python -m feishu_lineage.analyze --input work/fetched.json --out work/analysis.json
  python -m feishu_lineage.analyze --input work/fetched.json --header-row 2
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# --- A1 reference parsing -------------------------------------------------

CELL_REF = r"\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?"
COL_RANGE = r"\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}"
REF_TOKEN = rf"(?:{CELL_REF}|{COL_RANGE})"

# Sheet-qualified reference: 'Sheet name'!A1:B2 or Sheet1!A1:B2
SHEET_REF_RE = re.compile(
    rf"(?:(?:'((?:[^']|'')+)')|([A-Za-z0-9_一-鿿][A-Za-z0-9_一-鿿.\- ]*?))"
    rf"\s*!\s*({REF_TOKEN})"
)
UNQUAL_REF_RE = re.compile(
    rf"(?<![A-Za-z0-9_$'])({REF_TOKEN})(?![A-Za-z0-9_(])"
)
WHOLE_ROW_RE = re.compile(r"(?<![A-Za-z0-9_$])\d+:\d+(?![A-Za-z0-9_])")
NAMED_RE = re.compile(
    r"(?<![A-Za-z0-9_$])(?![A-Za-z_][A-Za-z0-9_.]*\s*\()"
    r"([A-Za-z_][A-Za-z0-9_.]*)"
)
NAMED_IGNORE = {
    "TRUE", "FALSE", "NULL",
    "REF", "N/A", "VALUE", "DIV/0", "NAME", "NUM", "GETTING_DATA",
}
IMPORTRANGE_RE = re.compile(
    r'IMPORTRANGE\s*\(\s*"([^"]*)"\s*,\s*"([^"]*)"\s*\)', re.IGNORECASE
)
DYNAMIC_RE = re.compile(r"\b(INDIRECT|OFFSET)\s*\(", re.IGNORECASE)
ERROR_SHEET_NAMES = {
    "REF", "N/A", "VALUE", "DIV/0", "NAME", "NUM", "NULL", "GETTING_DATA",
}


def col_to_index(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def index_to_col(n: int) -> str:
    s = ""
    n += 1
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def cell_value(cell) -> str:
    if not cell:
        return ""
    return str(cell.get("v") or "").strip()


def cell_formula(cell) -> str:
    if not cell:
        return ""
    f = str(cell.get("f") or "").strip()
    return f if f.startswith("=") else ""


def normalize_formula(formula: str) -> str:
    """Group drag-filled formulas: =B2*C2 and =B3*C3 -> =B#*C#.

    String literals are preserved verbatim, so IMPORTRANGE URLs and ranges
    are not mangled.
    """
    parts = re.split(r'("(?:[^"]|"")*")', formula.strip())
    out = []
    for i, part in enumerate(parts):
        if i % 2 == 1:  # double-quoted string literal
            out.append(part)
        else:
            part = part.replace("$", "")
            part = re.sub(
                r"(?<![A-Za-z0-9_$'])([A-Za-z]{1,3})(\d+)(?![A-Za-z0-9_(!'])",
                r"\1#",
                part,
            )
            out.append(part)
    s = "".join(out)
    s = re.sub(r"\s+", " ", s)
    return s


def parse_ref_columns(ref: str, max_range_cols: int = 50) -> tuple[list[str], str, bool]:
    """Return (column letters, raw ref, unresolved)."""
    r = ref.replace("$", "").upper()
    if ":" in r:
        left, right = r.split(":", 1)

        def first_col(part: str):
            m = re.match(r"([A-Z]{1,3})", part)
            return m.group(1) if m else None

        lc, rc = first_col(left), first_col(right)
        if not lc or not rc:
            return [], ref, True
        li, ri = col_to_index(lc), col_to_index(rc)
        if li > ri:
            li, ri = ri, li
        width = ri - li + 1
        if width > max_range_cols:
            return [], ref, True
        return [index_to_col(i) for i in range(li, ri + 1)], ref, False

    m = re.match(r"([A-Z]{1,3})", r)
    if not m:
        return [], ref, True
    return [m.group(1)], ref, False


def parse_range_string(range_str: str, max_range_cols: int = 50):
    """Parse an IMPORTRANGE range string like "'Sheet1'!A1:C3"."""
    s = range_str.strip()
    sheet = None
    ref = s
    if "!" in s:
        left, right = s.rsplit("!", 1)
        left = left.strip()
        if left.startswith("'") and left.endswith("'"):
            left = left[1:-1].replace("''", "'")
        sheet = left
        ref = right.strip()
    cols, raw, unresolved = parse_ref_columns(ref, max_range_cols)
    return cols, sheet, raw, unresolved


def resolve_sheet(name: str | None, sheet_titles: list[str]) -> str | None:
    if not name:
        return None
    n = name.strip()
    if n in sheet_titles:
        return n
    lower = {t.lower(): t for t in sheet_titles}
    return lower.get(n.lower())


def parse_formula_refs(
    formula: str,
    current_sheet: str,
    sheet_titles: list[str],
    max_range_cols: int = 50,
) -> dict:
    """Parse one formula into column-level dependencies + external/dynamic flags."""
    result: dict = {
        "deps": [],
        "external": [],
        "dynamic": False,
        "unresolved": [],
    }
    if not formula.startswith("="):
        return result

    if DYNAMIC_RE.search(formula):
        result["dynamic"] = True

    # IMPORTRANGE("url", "'Sheet'!A1:C3")
    spans: list[tuple[int, int]] = []
    for m in IMPORTRANGE_RE.finditer(formula):
        url, range_str = m.group(1), m.group(2)
        spans.append((m.start(), m.end()))
        cols, sheet_name, raw, unresolved = parse_range_string(
            range_str, max_range_cols
        )
        result["external"].append(
            {
                "url": url,
                "sheet": sheet_name,
                "columns": cols,
                "raw": raw,
                "unresolved": unresolved,
            }
        )

    work_chars = list(formula)
    for a, b in spans:
        for k in range(a, b):
            work_chars[k] = " "
    work = "".join(work_chars)

    # Remove double-quoted string literals.
    work = re.sub(r'"(?:[^"]|"")*"', lambda m: " " * len(m.group(0)), work)

    # Sheet-qualified refs.
    consumed: list[tuple[int, int]] = []
    for m in SHEET_REF_RE.finditer(work):
        quoted, unquoted, ref = m.group(1), m.group(2), m.group(3)
        sheet_name = quoted.replace("''", "'") if quoted else (unquoted or "").strip()

        # Ignore error tokens like #REF!A1
        if re.match(r"^[A-Za-z/0-9]+$", sheet_name) and sheet_name.upper() in ERROR_SHEET_NAMES:
            continue
        if m.start() > 0 and work[m.start() - 1] == "#":
            continue

        consumed.append((m.start(), m.end()))
        cols, raw, unresolved = parse_ref_columns(ref, max_range_cols)
        target = resolve_sheet(sheet_name, sheet_titles)
        if target is None:
            result["unresolved"].append(
                {"raw": m.group(0), "sheet": sheet_name, "reason": "找不到 sheet"}
            )
            continue
        if not cols:
            result["unresolved"].append(
                {"raw": m.group(0), "reason": "整行引用或超宽范围（无法映射到列）"}
            )
            continue
        for col in cols:
            result["deps"].append({"sheet": target, "column": col})

    work_list = list(work)
    for a, b in consumed:
        for k in range(a, b):
            work_list[k] = " "
    work = "".join(work_list)

    # Unqualified refs belong to the current sheet.
    unqual_consumed: list[tuple[int, int]] = []
    for m in UNQUAL_REF_RE.finditer(work):
        unqual_consumed.append((m.start(), m.end()))
        ref = m.group(1)
        cols, raw, unresolved = parse_ref_columns(ref, max_range_cols)
        if not cols:
            result["unresolved"].append(
                {"raw": ref, "reason": "整行引用或超宽范围（无法映射到列）"}
            )
            continue
        for col in cols:
            result["deps"].append({"sheet": current_sheet, "column": col})

    # Blank consumed refs before looking for whole-row refs and named ranges.
    work_list = list(work)
    for a, b in unqual_consumed:
        for k in range(a, b):
            work_list[k] = " "
    work = "".join(work_list)

    for m in WHOLE_ROW_RE.finditer(work):
        result["unresolved"].append(
            {"raw": m.group(0), "reason": "整行引用（无法映射到列）"}
        )
    for m in NAMED_RE.finditer(work):
        name = m.group(1)
        if name.upper() in NAMED_IGNORE:
            continue
        result["unresolved"].append(
            {"raw": name, "reason": "命名区域或未识别名称"}
        )

    # Dedupe: one formula cell counts once per target column.
    seen = set()
    deduped = []
    for dep in result["deps"]:
        key = (dep["sheet"], dep["column"])
        if key not in seen:
            seen.add(key)
            deduped.append(dep)
    result["deps"] = deduped

    seen_u = set()
    deduped_u = []
    for u in result["unresolved"]:
        key = (u.get("raw"), u.get("reason"))
        if key not in seen_u:
            seen_u.add(key)
            deduped_u.append(u)
    result["unresolved"] = deduped_u
    return result


# --- Header / column analysis ---------------------------------------------

def detect_header(rows: list, override: int | None = None) -> int:
    if override:
        return max(1, min(int(override), max(1, len(rows))))

    for i, row in enumerate(rows[:20]):
        cells = [c for c in row if c and (cell_value(c) or cell_formula(c))]
        if len(cells) < 2:
            continue
        text_like = 0
        for c in cells:
            if cell_formula(c):
                continue
            v = cell_value(c)
            if v and not re.fullmatch(r"-?\d+(?:\.\d+)?%?", v):
                text_like += 1
        if text_like / len(cells) >= 0.6:
            return i + 1
    return 1


def header_names(rows: list, header_row: int, ncols: int) -> list[str]:
    row = rows[header_row - 1] if 0 <= header_row - 1 < len(rows) else []
    names: list[str] = []
    seen: dict[str, int] = {}
    for j in range(ncols):
        cell = row[j] if j < len(row) else None
        name = cell_value(cell) or cell_formula(cell) or f"列{index_to_col(j)}"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        names.append(name)
    return names


def find_cycles(edges: list[dict]) -> list[list[str]]:
    """Detect cycles in formula -> referenced column graph."""
    graph: dict[str, set[str]] = {}
    for e in edges:
        if e.get("external"):
            continue
        a = f"{e['from_sheet']}!{e['from_col']}"
        b = f"{e['to_sheet']}!{e['to_col']}"
        graph.setdefault(a, set()).add(b)

    visited: set[str] = set()
    stack: list[str] = []
    in_stack: set[str] = set()
    cycles: list[list[str]] = []

    def dfs(node: str) -> None:
        visited.add(node)
        stack.append(node)
        in_stack.add(node)
        for nxt in graph.get(node, ()):
            if nxt not in visited:
                dfs(nxt)
            elif nxt in in_stack:
                idx = stack.index(nxt)
                cyc = stack[idx:] + [nxt]
                if cyc not in cycles:
                    cycles.append(cyc)
        stack.pop()
        in_stack.discard(node)

    for node in list(graph):
        if node not in visited:
            dfs(node)
    return cycles


def analyze_sheet(
    sheet: dict,
    all_titles: list[str],
    header_override: int | None,
    min_formula_ratio: float,
    max_range_cols: int,
) -> dict:
    title = sheet.get("title") or "未命名"
    rows = sheet.get("rows") or []
    warnings: list[str] = []

    if not rows:
        return {
            "sheet_id": sheet.get("sheet_id"),
            "title": title,
            "header_row": None,
            "row_count": sheet.get("used_rows", 0),
            "column_count": sheet.get("used_columns", 0),
            "columns": [],
            "edges": [],
            "cross_sheet_edges": [],
            "external_refs": [],
            "warnings": ["这张 sheet 没有数据"],
        }

    header_row = detect_header(rows, header_override)
    if header_override is None and header_row > 1:
        warnings.append(
            f"表头自动识别为第 {header_row} 行；如不对，用 --header-row 重新运行"
        )

    # Last used column.
    last_col = -1
    for row in rows:
        for j, c in enumerate(row):
            if c and (cell_value(c) or cell_formula(c)):
                last_col = max(last_col, j)
    ncols = max(last_col + 1, 0)

    names = header_names(rows, header_row, ncols)

    data_rows = [
        (i + 1, row)
        for i, row in enumerate(rows)
        if i + 1 > header_row
        and any(c and (cell_value(c) or cell_formula(c)) for c in row)
    ]

    columns = []
    for j in range(ncols):
        letter = index_to_col(j)
        non_empty = 0
        formula_count = 0
        samples: list[str] = []
        patterns: dict[str, dict] = {}

        for row_no, row in data_rows:
            cell = row[j] if j < len(row) else None
            if not cell:
                continue
            v = cell_value(cell)
            f = cell_formula(cell)
            if not v and not f:
                continue
            non_empty += 1
            if f:
                formula_count += 1
                norm = normalize_formula(f)
                p = patterns.get(norm)
                if p is None:
                    p = {
                        "formula": norm,
                        "count": 0,
                        "example_cell": f"{letter}{row_no}",
                        "example_formula": f,
                        "sample_value": v,
                        "dependencies": [],
                        "dynamic": False,
                        "external": [],
                    }
                    patterns[norm] = p
                p["count"] += 1
            elif len(samples) < 3:
                samples.append(v)

        ratio = formula_count / non_empty if non_empty else 0.0
        if non_empty == 0:
            role = "empty"
        elif ratio >= min_formula_ratio:
            role = "formula"
        elif ratio > 0:
            role = "mixed"
        else:
            role = "source"

        dep_counts: dict[tuple[str, str], int] = {}
        external_refs: list[dict] = []

        for p in patterns.values():
            parsed = parse_formula_refs(
                p["example_formula"], title, all_titles, max_range_cols
            )
            p["dependencies"] = parsed["deps"]
            p["dynamic"] = parsed["dynamic"]
            p["external"] = parsed["external"]
            p["unresolved"] = parsed["unresolved"]

            for dep in parsed["deps"]:
                key = (dep["sheet"], dep["column"])
                dep_counts[key] = dep_counts.get(key, 0) + p["count"]

            for ext in parsed["external"]:
                external_refs.append(
                    {
                        "from_col": letter,
                        "url": ext["url"],
                        "sheet": ext["sheet"],
                        "columns": ext["columns"],
                        "count": p["count"],
                    }
                )

            if parsed["dynamic"]:
                warnings.append(
                    f"{letter} 列含 INDIRECT/OFFSET，动态引用无法静态追踪"
                )
            for u in parsed["unresolved"]:
                warnings.append(
                    f"{letter} 列有无法解析的引用：{u.get('raw', '')}（{u.get('reason', '')}）"
                )
            if (
                not parsed["deps"]
                and not parsed["external"]
                and not parsed["dynamic"]
                and not parsed["unresolved"]
            ):
                warnings.append(
                    f"{letter} 列的公式没有解析到单元格引用，可能用了命名区域或常量："
                    f"{p['example_formula']}"
                )

        dependencies = [
            {"sheet": s, "column": c, "count": n}
            for (s, c), n in sorted(dep_counts.items(), key=lambda kv: (-kv[1], kv[0]))
        ]

        columns.append(
            {
                "letter": letter,
                "name": names[j] if j < len(names) else f"列{letter}",
                "role": role,
                "non_empty": non_empty,
                "formula_count": formula_count,
                "formula_ratio": round(ratio, 4),
                "sample_values": samples,
                "patterns": list(patterns.values()),
                "dependencies": dependencies,
            }
        )

    # Edges: formula column -> referenced column (dependency direction).
    edges: list[dict] = []
    for col in columns:
        for dep in col["dependencies"]:
            edges.append(
                {
                    "from_sheet": title,
                    "from_col": col["letter"],
                    "from_name": col["name"],
                    "to_sheet": dep["sheet"],
                    "to_col": dep["column"],
                    "count": dep["count"],
                }
            )

    # External edges (IMPORTRANGE) as pseudo-edges for rendering.
    external_edges: list[dict] = []
    for col in columns:
        for p in col["patterns"]:
            for ext in p["external"]:
                external_edges.append(
                    {
                        "from_sheet": title,
                        "from_col": col["letter"],
                        "from_name": col["name"],
                        "url": ext["url"],
                        "external_sheet": ext["sheet"],
                        "external_columns": ext["columns"],
                        "count": p["count"],
                    }
                )

    cross_sheet_edges = [e for e in edges if e["to_sheet"] != title]
    warnings = list(dict.fromkeys(warnings))

    return {
        "sheet_id": sheet.get("sheet_id"),
        "title": title,
        "header_row": header_row,
        "row_count": sheet.get("used_rows", len(rows)),
        "column_count": ncols,
        "columns": columns,
        "edges": edges,
        "cross_sheet_edges": cross_sheet_edges,
        "external_edges": external_edges,
        "external_refs": [
            {
                "from_col": e["from_col"],
                "url": e["url"],
                "sheet": e["external_sheet"],
                "columns": e["external_columns"],
                "count": e["count"],
            }
            for e in external_edges
        ],
        "warnings": warnings,
    }


def analyze_fetched(
    fetched: dict,
    header_row: int | None = None,
    min_formula_ratio: float = 0.8,
    max_range_cols: int = 50,
) -> dict:
    """Build the analysis payload from a fetched.json object."""
    sheets = fetched.get("sheets") or []
    all_titles = [s.get("title") or "未命名" for s in sheets]

    analyzed = [
        analyze_sheet(
            s,
            all_titles,
            header_row,
            min_formula_ratio,
            max_range_cols,
        )
        for s in sheets
    ]

    role_counts = {"source": 0, "formula": 0, "mixed": 0, "empty": 0}
    all_edges = []
    all_external = []
    all_warnings = list(fetched.get("warnings") or [])
    for sh in analyzed:
        for col in sh["columns"]:
            role_counts[col["role"]] = role_counts.get(col["role"], 0) + 1
        all_edges.extend(sh["edges"])
        all_external.extend(sh.get("external_refs") or [])
        all_warnings.extend(sh.get("warnings") or [])

    # Sheet-level edge aggregation: data flow direction (source sheet -> formula sheet).
    sheet_edge_counts: dict[tuple[str, str], int] = {}
    for e in all_edges:
        key = (e["to_sheet"], e["from_sheet"])
        sheet_edge_counts[key] = sheet_edge_counts.get(key, 0) + e["count"]
    sheet_edges = [
        {"from_sheet": a, "to_sheet": b, "count": n}
        for (a, b), n in sorted(sheet_edge_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]

    cycles = find_cycles(all_edges)
    for cyc in cycles[:20]:
        all_warnings.append("检测到循环引用：" + " → ".join(cyc))
    all_warnings = list(dict.fromkeys(all_warnings))

    return {
        "spreadsheet": {
            "title": fetched.get("spreadsheet_title"),
            "url": fetched.get("source_url"),
            "token": fetched.get("spreadsheet_token"),
            "fetched_at": fetched.get("fetched_at"),
        },
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "sheets": analyzed,
        "global": {
            "role_counts": role_counts,
            "sheet_edges": sheet_edges,
            "external_refs": all_external,
            "cycles": cycles,
            "warnings": all_warnings,
        },
        "assumptions": {
            "header_row": "默认取第一行“有多个文本单元格”的行；可用 --header-row 覆盖",
            "formula_column": f"公式单元格占非空单元格 >= {min_formula_ratio:.0%} 视为公式列",
            "source_column": "非公式、人工录入的列",
            "primary_key": "当前版本不做主键判定",
            "granularity": "列级；同一列不同公式按模式聚合",
            "importrange": "只标外部引用，不递归读取源文件",
            "dynamic_refs": "INDIRECT/OFFSET 等动态引用无法静态追踪",
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="分析飞书表格列级数据血缘")
    ap.add_argument("--input", default="work/fetched.json")
    ap.add_argument("--out", default="work/analysis.json")
    ap.add_argument("--header-row", type=int, default=None, help="强制表头行号（1-based）")
    ap.add_argument(
        "--min-formula-ratio",
        type=float,
        default=0.8,
        help="公式列阈值：公式单元格占非空单元格的比例",
    )
    ap.add_argument(
        "--max-range-cols",
        type=int,
        default=50,
        help="引用范围超过多少列时不展开，标为无法解析",
    )
    args = ap.parse_args()

    fetched = json.loads(Path(args.input).read_text(encoding="utf-8"))
    out = analyze_fetched(
        fetched,
        header_row=args.header_row,
        min_formula_ratio=args.min_formula_ratio,
        max_range_cols=args.max_range_cols,
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    role_counts = out["global"]["role_counts"]
    print(f"[analyze] 已写入 {out_path}", file=sys.stderr)
    print(
        f"[analyze] 列角色统计：源数据 {role_counts.get('source', 0)}，"
        f"公式 {role_counts.get('formula', 0)}，混合 {role_counts.get('mixed', 0)}，"
        f"空 {role_counts.get('empty', 0)}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

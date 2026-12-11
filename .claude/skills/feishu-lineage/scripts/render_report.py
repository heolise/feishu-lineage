#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render an HTML lineage report from analysis.json (+ optional explanations.json).

Usage:
  python -I render_report.py --analysis work/analysis.json \
      --explanations work/explanations.json --out work/report.html
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def find_browser() -> str | None:
    """Locate Edge/Chrome for pre-rendering Mermaid to inline SVG."""
    candidates: list[str] = []
    for name in ("msedge", "chrome", "chromium", "google-chrome", "microsoft-edge"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    if os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        candidates += [
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
            os.path.join(local, r"Microsoft\Edge\Application\msedge.exe"),
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            os.path.join(local, r"Google\Chrome\Application\chrome.exe"),
        ]
    elif sys.platform == "darwin":
        candidates += [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    return None


def static_render(html_path: Path) -> bool:
    """Pre-render Mermaid diagrams to inline SVG so the HTML works offline."""
    browser = find_browser()
    if not browser:
        print(
            "[render] 没找到 Edge/Chrome，保留 CDN 版 HTML（看图需要联网）",
            file=sys.stderr,
        )
        return False

    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--virtual-time-budget=20000",
        "--dump-dom",
        html_path.resolve().as_uri(),
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=90,
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[render] 预渲染失败：{exc}；保留 CDN 版 HTML", file=sys.stderr)
        return False

    dom = proc.stdout or ""
    if proc.returncode != 0 or "<svg" not in dom.lower():
        print(
            "[render] Mermaid 没有渲染出 SVG；保留 CDN 版 HTML",
            file=sys.stderr,
        )
        return False

    dom = re.sub(
        r'<script[^>]*src="[^"]*mermaid[^"]*"[^>]*>\s*</script>',
        "",
        dom,
        flags=re.IGNORECASE,
    )
    dom = re.sub(r'<script id="mermaid-vendor">[\s\S]*?</script>', "", dom)
    dom = re.sub(r"<script>\s*if \(window\.mermaid\)[\s\S]*?</script>", "", dom)
    html_path.write_text(dom, encoding="utf-8")
    print(f"[render] 已内嵌 SVG，离线可看：{html_path}", file=sys.stderr)
    return True

ROLE_LABELS = {
    "source": "源数据",
    "formula": "公式",
    "mixed": "混合",
    "empty": "空列",
}


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def mlabel(value) -> str:
    """Sanitize spreadsheet text before it goes into a Mermaid label.

    Spreadsheet content is untrusted: a field/sheet name must never be able
    to inject HTML or a script into the generated report. Full-width
    characters are used instead of HTML entities so Mermaid renders them as
    literal text without a second escape pass.
    """
    s = str(value)
    s = s.replace("&", "＆").replace('"', "'")
    s = s.replace("<", "＜").replace(">", "＞")
    s = s.replace("[", "（").replace("]", "）")
    s = s.replace("{", "（").replace("}", "）")
    s = s.replace("\n", " ").replace("\r", " ")
    return s


def mid(prefix: str, *parts) -> str:
    raw = "_".join(str(p) for p in parts)
    safe = re.sub(r"[^A-Za-z0-9_]", "_", raw)
    return f"{prefix}_{safe}"


def badge(role: str) -> str:
    label = ROLE_LABELS.get(role, role)
    return f'<span class="badge {esc(role)}">{esc(label)}</span>'


def deps_text(deps: list[dict], role: str = "") -> str:
    if not deps:
        if role == "source":
            return '<span class="muted">—（原始数据）</span>'
        return '<span class="muted">—</span>'
    return "、".join(f"{esc(d['sheet'])}!{esc(d['column'])}" for d in deps)


def pattern_deps_text(pattern: dict) -> str:
    parts = []
    for d in pattern.get("dependencies") or []:
        parts.append(f"{esc(d['sheet'])}!{esc(d['column'])}")
    for e in pattern.get("external") or []:
        cols = ",".join(e.get("columns") or [])
        parts.append(f"外部表 {esc(e.get('url', ''))} {esc(e.get('sheet') or '')}!{esc(cols)}")
    if not parts:
        return '<span class="muted">—</span>'
    return "<br>".join(parts)


def build_sheet_graph(sheet: dict, sheet_idx: int) -> tuple[str, bool]:
    """Return (mermaid source, truncated?)."""
    title = sheet.get("title") or "Sheet"
    cols = sheet.get("columns") or []
    edges = sheet.get("edges") or []
    external_edges = sheet.get("external_edges") or []

    involved = set()
    for e in edges:
        involved.add((e["from_sheet"], e["from_col"]))
        involved.add((e["to_sheet"], e["to_col"]))
    for e in external_edges:
        involved.add((e["from_sheet"], e["from_col"]))

    truncated = False
    if len(cols) > 80:
        cols = [
            c
            for c in cols
            if (title, c["letter"]) in involved
            or c["role"] in ("formula", "mixed")
        ]
        truncated = True

    by_letter = {c["letter"]: c for c in cols}
    lines = ["flowchart LR"]
    classes = []

    def add_node(col: dict):
        node = mid("n", sheet_idx, col["letter"])
        label = mlabel(f"{col['letter']} {col.get('name') or ''}")
        role_label = ROLE_LABELS.get(col.get("role", ""), col.get("role", ""))
        lines.append(f'  {node}["{label}<br/>{role_label}"]')
        classes.append((node, col.get("role", "empty")))
        return node

    node_for: dict[str, str] = {}
    for c in cols:
        node_for[c["letter"]] = add_node(c)

    ext_nodes: dict[str, str] = {}

    def add_ext_node(sheet_name: str, col_letter: str) -> str:
        key = f"{sheet_name}!{col_letter}"
        if key not in ext_nodes:
            node = mid("x", sheet_idx, len(ext_nodes))
            ext_nodes[key] = node
            label = mlabel(f"{sheet_name}!{col_letter}")
            lines.append(f'  {node}["{label}<br/>外部列"]')
            classes.append((node, "ext"))
        return ext_nodes[key]

    seen_edges = set()
    for e in edges:
        from_node = node_for.get(e["from_col"])
        if from_node is None and (title, e["from_col"]) in involved:
            from_node = mid("n", sheet_idx, e["from_col"])
        if from_node is None:
            continue
        if e["to_sheet"] == title:
            to_node = node_for.get(e["to_col"]) or mid("n", sheet_idx, e["to_col"])
        else:
            to_node = add_ext_node(e["to_sheet"], e["to_col"])
        key = (to_node, from_node, e["count"])
        if key in seen_edges:
            continue
        seen_edges.add(key)
        # Data flow: referenced column -> formula column
        lines.append(f"  {to_node} --> {from_node}")

    for k, e in enumerate(external_edges):
        from_node = node_for.get(e["from_col"])
        if from_node is None:
            continue
        node = mid("u", sheet_idx, k)
        url = e.get("url") or "外部表"
        short = url if len(url) <= 60 else url[:57] + "…"
        label = mlabel(short)
        lines.append(f'  {node}["{label}<br/>IMPORTRANGE"]')
        classes.append((node, "ext"))
        lines.append(f"  {node} --> {from_node}")

    lines.append(
        "  classDef source fill:#e8f5e9,stroke:#2e7d32,color:#1f2329;"
    )
    lines.append(
        "  classDef formula fill:#e3f2fd,stroke:#1565c0,color:#1f2329;"
    )
    lines.append(
        "  classDef mixed fill:#fff3e0,stroke:#ef6c00,color:#1f2329;"
    )
    lines.append(
        "  classDef empty fill:#eef0f3,stroke:#9aa0a6,color:#646a73;"
    )
    lines.append(
        "  classDef ext fill:#f3e5f5,stroke:#7b1fa2,color:#1f2329;"
    )
    for node, role in classes:
        lines.append(f"  class {node} {role};")
    return "\n".join(lines), truncated


def build_sheet_level_graph(analysis: dict) -> str:
    sheets = analysis.get("sheets") or []
    sheet_edges = (analysis.get("global") or {}).get("sheet_edges") or []
    external_refs = (analysis.get("global") or {}).get("external_refs") or []

    lines = ["flowchart LR"]
    title_to_node: dict[str, str] = {}
    for i, sh in enumerate(sheets):
        title = sh.get("title") or f"Sheet{i + 1}"
        node = mid("s", i)
        title_to_node[title] = node
        lines.append(f'  {node}["{mlabel(title)}"]')

    if not sheet_edges and not external_refs:
        lines.append('  empty["没有跨 sheet 引用"]')
        return "\n".join(lines)

    for e in sheet_edges:
        if e["from_sheet"] == e["to_sheet"]:
            continue  # internal references are shown in the per-sheet graph
        a = title_to_node.get(e["from_sheet"])
        b = title_to_node.get(e["to_sheet"])
        if a and b:
            lines.append(f"  {a} --> {b}")

    url_counts: dict[str, int] = {}
    for ref in external_refs:
        url = ref.get("url") or "外部表"
        url_counts[url] = url_counts.get(url, 0) + int(ref.get("count", 1))

    for i, (url, count) in enumerate(url_counts.items()):
        node = mid("u", i)
        short = url if len(url) <= 60 else url[:57] + "…"
        lines.append(f'  {node}["{mlabel(short)}<br/>外部表"]')
        # External refs are listed per column; attach to the sheet that owns them.
        owner = None
        for sh in sheets:
            for col in sh.get("columns") or []:
                for p in col.get("patterns") or []:
                    for ext in p.get("external") or []:
                        if ext.get("url") == url:
                            owner = sh.get("title")
                            break
        if owner and owner in title_to_node:
            lines.append(f"  {node} --> {title_to_node[owner]}")

    lines.append("  classDef ext fill:#f3e5f5,stroke:#7b1fa2,color:#1f2329;")
    return "\n".join(lines)


def render_column_table(sheet: dict, explanations: dict) -> str:
    title = sheet.get("title") or ""
    col_exp = explanations.get("column_explanations") or {}
    rows = []
    for col in sheet.get("columns") or []:
        key = f"{title}!{col['letter']}"
        exp = col_exp.get(key) or ""
        rows.append(
            "<tr>"
            f"<td class='mono'>{esc(col['letter'])}</td>"
            f"<td><strong>{esc(col.get('name') or '')}</strong></td>"
            f"<td>{badge(col.get('role', 'empty'))}</td>"
            f"<td>{esc(col.get('non_empty', 0))}</td>"
            f"<td>{esc(col.get('formula_count', 0))}</td>"
            f"<td>{deps_text(col.get('dependencies') or [], col.get('role', ''))}</td>"
            f"<td>{esc(exp) if exp else '<span class=\"muted\">待补充</span>'}</td>"
            "</tr>"
        )
    if not rows:
        return '<p class="muted">这张 sheet 没有可分析的列。</p>'
    return (
        "<table><thead><tr>"
        "<th>列</th><th>字段名</th><th>角色</th><th>非空</th><th>公式数</th>"
        "<th>引用了哪些列</th><th>大白话</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def render_pattern_table(sheet: dict, explanations: dict) -> str:
    title = sheet.get("title") or ""
    pat_exp = explanations.get("pattern_explanations") or {}
    rows = []
    for col in sheet.get("columns") or []:
        for p in col.get("patterns") or []:
            key = f"{title}|{p['formula']}"
            exp = pat_exp.get(key) or ""
            rows.append(
                "<tr>"
                f"<td class='mono'>{esc(col['letter'])} {esc(col.get('name') or '')}</td>"
                f"<td><code>{esc(p.get('formula') or '')}</code></td>"
                f"<td>{esc(p.get('count', 0))}</td>"
                f"<td class='mono'>{esc(p.get('example_cell') or '')}</td>"
                f"<td><code>{esc(p.get('example_formula') or '')}</code></td>"
                f"<td>{pattern_deps_text(p)}</td>"
                f"<td>{esc(exp) if exp else '<span class=\"muted\">待补充</span>'}</td>"
                "</tr>"
            )
    if not rows:
        return '<p class="muted">没有检测到公式。</p>'
    return (
        "<table><thead><tr>"
        "<th>列</th><th>公式模式</th><th>次数</th><th>示例单元格</th>"
        "<th>示例公式</th><th>引用了哪些列</th><th>大白话</th>"
        "</tr></thead><tbody>"
        + "".join(rows)
        + "</tbody></table>"
    )


def render_sheet_section(sheet: dict, idx: int, explanations: dict) -> str:
    title = sheet.get("title") or f"Sheet{idx + 1}"
    summary = (explanations.get("sheet_summaries") or {}).get(title) or ""
    mermaid, truncated = build_sheet_graph(sheet, idx)
    note_bits = []
    if sheet.get("header_row"):
        note_bits.append(f"表头第 {sheet['header_row']} 行")
    note_bits.append(
        f"已分析 {sheet.get('row_count', 0)} 行 × {sheet.get('column_count', 0)} 列"
    )
    if sheet.get("sheet_row_count") and sheet.get("sheet_column_count"):
        note_bits.append(
            f"sheet 尺寸 {sheet['sheet_row_count']} × {sheet['sheet_column_count']}"
        )
    note = " · ".join(note_bits)

    warnings_html = ""
    if sheet.get("warnings"):
        items = "".join(f"<li>{esc(w)}</li>" for w in sheet["warnings"])
        warnings_html = f'<div class="warn"><strong>提示</strong><ul>{items}</ul></div>'

    trunc_html = (
        '<p class="note">图较大，只显示了与依赖关系相关的列。</p>'
        if truncated
        else ""
    )

    graph_html = ""
    if sheet.get("columns"):
        graph_html = f"""
<h3>列级血缘图</h3>
<p class="note">箭头表示数据流向：被引用的列 → 公式列。虚线框内容为其他 sheet 的列或外部表。</p>
{trunc_html}
<div class="mermaid">
{mermaid}
</div>

<details>
  <summary>公式模式与大白话解释</summary>
  {render_pattern_table(sheet, explanations)}
</details>
"""

    return f"""
<h2>Sheet：{esc(title)}</h2>
<div class="card">
  <div class="note">{esc(note)}</div>
  {f'<p>{esc(summary)}</p>' if summary else ''}
  {warnings_html}
  <h3>字段与列角色</h3>
  {render_column_table(sheet, explanations)}
</div>
{graph_html}
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="渲染飞书数据血缘 HTML 报告")
    ap.add_argument("--analysis", default="work/analysis.json")
    ap.add_argument("--explanations", default="work/explanations.json")
    ap.add_argument("--out", default="work/report.html")
    ap.add_argument("--template", default=None)
    ap.add_argument(
        "--no-static",
        action="store_true",
        help="不预渲染 SVG，保留依赖 CDN 的 HTML",
    )
    args = ap.parse_args()

    analysis = json.loads(Path(args.analysis).read_text(encoding="utf-8"))
    explanations = {}
    exp_path = Path(args.explanations)
    if exp_path.exists():
        explanations = json.loads(exp_path.read_text(encoding="utf-8"))

    template_path = (
        Path(args.template)
        if args.template
        else Path(__file__).resolve().parent.parent / "templates" / "report_template.html"
    )
    template = template_path.read_text(encoding="utf-8")

    # Embed Mermaid locally so both the pre-render step and the fallback HTML
    # work without network access.
    vendor_path = (
        Path(__file__).resolve().parent.parent
        / "templates"
        / "vendor"
        / "mermaid.min.js"
    )
    if vendor_path.exists():
        vendor_js = vendor_path.read_text(encoding="utf-8")
        template = template.replace(
            '<script src="https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.min.js"></script>',
            f'<script id="mermaid-vendor">\n{vendor_js}\n</script>',
        )

    spreadsheet = analysis.get("spreadsheet") or {}
    title = spreadsheet.get("title") or "飞书表格"
    subtitle_bits = []
    if spreadsheet.get("url"):
        subtitle_bits.append(esc(spreadsheet["url"]))
    subtitle_bits.append(f"生成时间：{esc(analysis.get('generated_at', ''))}")
    subtitle = " · ".join(subtitle_bits)

    sheets = analysis.get("sheets") or []
    legend = """
<div class="legend">
  <span><i class="dot source"></i>源数据列</span>
  <span><i class="dot formula"></i>公式列</span>
  <span><i class="dot mixed"></i>混合列</span>
  <span><i class="dot ext"></i>外部列/外部表</span>
</div>
"""
    body: list[str] = [legend]

    for idx, sheet in enumerate(sheets):
        body.append(render_sheet_section(sheet, idx, explanations))

    global_info = analysis.get("global") or {}
    has_cross = any(
        e["from_sheet"] != e["to_sheet"]
        for e in (global_info.get("sheet_edges") or [])
    )
    has_ext = bool(global_info.get("external_refs"))
    if has_cross or has_ext:
        sheet_graph = build_sheet_level_graph(analysis)
        body.append(
            "<h2>跨 sheet 数据流</h2>"
            '<p class="note">按 sheet 聚合；箭头方向是数据流向。</p>'
            f'<div class="mermaid">\n{sheet_graph}\n</div>'
        )
    else:
        body.append(
            "<h2>跨 sheet 数据流</h2>"
            '<p class="note">没有跨 sheet 引用。</p>'
        )

    external_refs = (analysis.get("global") or {}).get("external_refs") or []
    if external_refs:
        rows = "".join(
            "<tr>"
            f"<td>{esc(r.get('from_col', ''))}</td>"
            f"<td class='mono'>{esc(r.get('url', ''))}</td>"
            f"<td>{esc(r.get('sheet') or '')}</td>"
            f"<td>{esc(','.join(r.get('columns') or []))}</td>"
            f"<td>{esc(r.get('count', 1))}</td>"
            "</tr>"
            for r in external_refs
        )
        body.append(
            "<h2>外部引用（IMPORTRANGE）</h2>"
            "<table><thead><tr><th>来自列</th><th>源表格 URL</th>"
            "<th>源 sheet</th><th>源列</th><th>次数</th></tr></thead><tbody>"
            + rows
            + "</tbody></table>"
        )

    global_warnings = (analysis.get("global") or {}).get("warnings") or []
    if global_warnings:
        items = "".join(f"<li>{esc(w)}</li>" for w in global_warnings)
        body.append(
            '<h2>全局提示</h2><div class="warn"><ul>'
            + items
            + "</ul></div>"
        )

    content = "\n".join(body)
    html_out = (
        template.replace("{{TITLE}}", esc(f"{title} · 数据血缘报告"))
        .replace("{{SUBTITLE}}", subtitle)
        .replace("{{CONTENT}}", content)
    )

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(html_out, encoding="utf-8")
    print(f"[render] 已写入 {out_path}", flush=True)
    if not args.no_static:
        static_render(out_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

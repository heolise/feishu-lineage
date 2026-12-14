---
name: feishu-lineage
description: 分析飞书在线电子表格的数据血缘。读取所有或指定 sheet，识别字段与列角色（源数据/公式/混合/空列），解析公式引用和跨表依赖，在对话内输出列角色、列级依赖图和大白话解释，并每次导出 HTML。Use when the user shares a Feishu/Lark spreadsheet URL and asks for data lineage, field dependencies, formula explanation, column role analysis, or "这张表的数据是怎么来的".
---

# 飞书表格数据血缘分析

把一个飞书在线电子表格（Sheets，不是多维表格 Base）翻译成：

- 每张 sheet 的字段清单和列角色：**源数据列 / 公式列 / 混合列 / 空列**
- **列级血缘图**：谁引用了谁、跨 sheet 怎么流、`IMPORTRANGE` 引了哪个外部表
- 每个**公式模式**的大白话解释
- 一个自包含 HTML 报告 + 一段聊天里的 Markdown 摘要

MVP **不做主键判定**。主键是推断，后续版本再议。

## 前置检查

必须用 **user 身份** 读表格（bot 通常没有表格权限）：

```bash
lark-cli auth status
```

确认 `identities.user.status` 是 `ready`。如果不是：

```bash
lark-cli auth login --domain sheets --no-wait --json
# 把 verification_url 和二维码给用户，用户授权后再：
lark-cli auth login --device-code <device_code>
```

## 工作流

在项目根目录执行（路径按实际调整）。以下命令依赖已安装本插件包（`pip install -e .` 或 `pip install feishu-lineage`）。

### 1. 取数

```bash
python -I -m feishu_lineage.fetch \
  --url "https://xxx.feishu.cn/sheets/TOKEN" \
  --out work/fetched.json
```

默认读所有 sheet。只读指定 sheet：

```bash
--sheets "Sheet1,Sheet2"        # 名称或 sheet_id，逗号分隔
```

大表保护（默认每张最多 5000 行 × 200 列，超出会在报告里提示）：

```bash
--max-rows 10000 --max-cols 100
```

### 2. 分析

```bash
python -I .claude/skills/feishu-lineage/scripts/analyze_lineage.py \
  --input work/fetched.json \
  --out work/analysis.json
```

表头自动识别不对时，强制指定（1-based）：

```bash
--header-row 2
```

公式列阈值默认 80%（公式单元格 / 非空单元格），可调：

```bash
--min-formula-ratio 0.6
```

### 3. 写大白话解释（Claude 自己完成）

读取 `work/analysis.json`，写 `work/explanations.json`。**不要**把原始单元格数据全塞进上下文；只看 `columns[].patterns`、`dependencies`、`sample_values`。

格式：

```json
{
  "sheet_summaries": {
    "订单": "这张表是订单明细，A-F 列是录入信息，G/H 列由公式算出。"
  },
  "column_explanations": {
    "订单!E": "税额：用金额乘以税率得到，每行都套同一个公式。",
    "订单!F": "含税金额：金额加税额。"
  },
  "pattern_explanations": {
    "订单|=C#*D#": "把同一行的金额（C 列）乘以税率（D 列），得到税额。",
    "汇总|=SUMIF(订单!B:B,A#,订单!F:F)": "拿当前行的客户名，去订单表的客户列里找所有匹配行，把这些行的含税金额加起来。"
  }
}
```

Key 规则：

- `column_explanations`：`"<sheet标题>!<列字母>"`，例如 `"订单!E"`。
- `pattern_explanations`：`"<sheet标题>|<归一化公式>"`，归一化公式就是 `analysis.json` 里 `patterns[].formula` 原样。
- 每个公式模式写 **1-3 句人话**：输入是什么、做了什么、输出是什么。用真实字段名，不要只复述函数名。
- 公式里出现 `INDIRECT/OFFSET` 或“无法解析”的引用，要明确说“这部分无法静态追踪”，不要编。
- 源数据列写“这列是人工录入/外部导入的原始数据”，不要硬编业务含义。
- 解释要能脱离公式看懂；例子优先用 `sample_values` 里的真实值。

### 4. 每次导出 HTML

解释写完后，**每次都运行**（不要只在用户开口要时才生成）：

```bash
python -I .claude/skills/feishu-lineage/scripts/render_report.py \
  --analysis work/analysis.json \
  --explanations work/explanations.json \
  --out work/report.html
```

- 默认输出 `work/report.html`；用户指定路径就用用户的。
- 渲染脚本会自动调用本机 Edge/Chrome，把 Mermaid 图**预渲染成内嵌 SVG**，所以导出的 HTML **离线也能看图**。
- 如果本机没有 Edge/Chrome，会保留 CDN 版 HTML（看图需要联网），脚本会在 stderr 提示。
- 需要强制保留 CDN 版时加 `--no-static`。
- 如果所有 sheet 都没有数据：直接说“没有数据”，**不要**运行这一步，也不要生成空 HTML。

### 5. 交付：对话内图表 + 文字 + HTML 路径

在对话里给：

1. 每张 sheet 的列角色表：列、字段名、角色、**引用了哪些列**、大白话。源数据列不引用别人，写“—（原始数据）”。
2. 一张 **Mermaid 血缘图代码块**（`flowchart LR`，箭头从被引用列指向公式列，**不标引用次数**）。角色颜色：绿=源数据，蓝=公式，橙=混合，紫=外部。
3. 每个公式模式的大白话解释（只解释不同模式，不逐行重复）。
4. 关键跨 sheet 流向（例如 `订单!B/F → 汇总!B/C`）和警告（动态引用、未知 sheet、循环引用）。
5. **HTML 导出路径**（默认 `work/report.html`），这是每次必给的交付物。

## 输出说明

`analysis.json` 的关键字段：

- `sheets[].columns[]`：`letter`、`name`、`role`、`non_empty`、`formula_count`、`formula_ratio`、`dependencies`、`patterns`
- `sheets[].edges[]`：`from_sheet/from_col`（公式列）→ `to_sheet/to_col`（被引用列）
- `global.sheet_edges[]`：按 sheet 聚合的数据流（源 sheet → 公式 sheet）
- `global.external_refs[]`：`IMPORTRANGE` 外部引用
- `global.warnings[]`：动态引用、未知 sheet、循环引用等

## 限制（别对用户隐瞒）

- **不做主键判定**。别在报告里假装知道主键。
- `INDIRECT` / `OFFSET` 等动态引用无法静态解析，只标注。
- `IMPORTRANGE` 只画外部边，**不递归**读取源表格；URL 原样展示。
- 列级粒度：同一列里不同公式按模式聚合；格子级细节看 `patterns[].example_cell`。
- 表头默认取第一行“有多个文本单元格”的行；多行表头/合并单元格可能识别错，用 `--header-row` 纠正。
- 读取上限默认 5000 行 × 200 列；超限会在报告里提示。
- 公式模式归一化会把行号替换成 `#`（`=B2*C2` → `=B#*C#`），所以同一模式的不同行会合并。

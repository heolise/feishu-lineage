# 架构说明

## 1. 两条链路

这个项目不是单一应用，而是“**分析流水线 + 本地 Web 工作台**”两层：

```text
飞书在线表格
   │  lark-cli（user 身份）
   ▼
fetch_workbook.py  ──► work/fetched.json
   │
analyze_lineage.py ──► work/analysis.json
   │
   ├── render_report.py ──► work/report.html（可选导出，离线 SVG）
   │
   └── FastAPI /api/analysis ──► React Web 工作台
                                   │
                                   ├── 列级配方流水线（RecipeLineage）
                                   ├── 字段 token 编辑器（FormulaWorkbench）
                                   └── POST /api/formula/generate
                                            │
                                            ▼
                                   本机 Claude CLI
```

- **分析层**在 `.claude/skills/feishu-lineage/`，是一个 Claude Code skill，也可以直接跑 Python 脚本。
- **交互层**在 `web/` + `server/`，是当前的主要使用形态。打开后读取 `work/analysis.json`，无需重新分析。

## 2. 目录职责

| 路径 | 职责 | 是否源码 |
|---|---|---|
| `.claude/skills/feishu-lineage/` | 取数、分析、HTML 导出的 skill 与脚本 | 是 |
| `server/app.py` | FastAPI：静态页面、`/api/analysis`、`/api/formula/generate` | 是 |
| `server/formula.py` | 构造公式提示词、调用本机 Claude CLI、解析 JSON | 是 |
| `server/formula_validate.py` | 请求校验 + 生成公式校验（未知引用、#、动态/整行/命名区域） | 是 |
| `web/src/App.tsx` | 页面骨架、图例/工作表横条、字段选择状态 | 是 |
| `web/src/components/FieldPalette.tsx` | 左侧字段库；点击后调用 workbench 插入 token | 是 |
| `web/src/components/RecipeLineage.tsx` | 列级配方流水线：sheet lane、源字段、输入 → 目标 | 是 |
| `web/src/components/FormulaWorkbench.tsx` | 目标列、行号、彩色 token 输入、生成/复制结果 | 是 |
| `web/src/theme.ts` | 角色颜色、sheet 颜色、统一排序辅助（后续） | 是 |
| `web/src/types.ts` | `analysis.json` 与 API 的类型契约 | 是 |
| `web/tests/` | UI smoke / token 插入 / 公式生成 / 性能预算测试 | 是 |
| `tests/` | Python 回归：XSS、公式 validator、parser 边界 | 是 |
| `scripts/dev/seed_test_sheet.py` | 写演示数据（参数化 token / sheet id） | 是 |
| `start_web.py` | 一键启动（生产 8000；`--dev` 5173；`--rebuild`） | 是 |
| `work/` | 运行产物（fetched/analysis/explanations/report/截图） | 否 |
| `web/dist/` | 前端构建产物 | 否 |
| `web/node_modules/` | 依赖 | 否 |
| `docs/` | 架构、测试、API 笔记、清理方案、决策记录 | 是 |

## 3. 数据契约 `analysis.json`

核心结构（简化）：

```json
{
  "spreadsheet": {"title": "...", "url": "...", "token": "..."},
  "sheets": [
    {
      "title": "订单",
      "header_row": 1,
      "columns": [
        {
          "letter": "E",
          "name": "税额",
          "role": "formula",
          "dependencies": [{"sheet": "订单", "column": "C", "count": 5}],
          "patterns": [
            {"formula": "=C#*D#", "example_formula": "=C2*D2", "example_cell": "E2", "count": 5}
          ]
        }
      ],
      "edges": [
        {"from_sheet": "订单", "from_col": "E", "to_sheet": "订单", "to_col": "C", "count": 5}
      ]
    }
  ],
  "global": {
    "sheet_edges": [{"from_sheet": "订单", "to_sheet": "汇总", "count": 9}],
    "warnings": []
  }
}
```

- `columns[].role`：`source` / `formula` / `mixed` / `empty`。
- `edges[].from_*` 是公式列，`to_*` 是被引用列。
- `patterns[].formula` 是归一化模式（行号被替换成 `#`）；`example_formula` 是真实公式，用于展示与提示词。
- `global.sheet_edges` 是 sheet 级聚合（源 → 公式）。

## 4. 公式生成流程

1. 用户在左侧点字段 → `FormulaWorkbench.insertFieldToken(field)`。
2. 编辑器在光标处插入彩色 token（`[订单!C 金额]`），并在 `syncEditor()` 中：
   - 序列化纯文本 intent（排除 token 里的 × 按钮）；
   - 从 `.intent-token` 收集结构化字段；
   - 通过 `onFieldsChange` 同步给 `App`，用于左侧按钮和配方高亮。
3. 点“生成公式” → `POST /api/formula/generate`，请求：

```json
{
  "target": {"sheet": "订单", "column": "G", "row": 2},
  "fields": [{"sheet": "订单", "column": "C", "name": "金额"}],
  "intent": "[订单!C 金额] 超过 1000 标大额"
}
```

4. `server/formula.py` 把目标列、同 sheet 字段、其他被选 sheet 的字段、已有公式模式、用户意图拼成提示词。
5. 调用本机 Claude CLI（`node .../claude-code/cli.js -p ... --model haiku`），把返回解析成 `{formula, explanation, assumptions, warnings}`。
6. 前端展示公式、大白话、假设、注意事项。**不写回飞书**。

## 4.1 验证与安全

- **请求校验**：`server/app.py` 在调用 Claude 前检查 target/field 是否存在，不存在返回 422 + 明确字段。
- **公式校验**：`server/formula_validate.py` 在返回前检查：
  - `#` 占位符、未知列、未知 sheet → 拒绝；
  - `INDIRECT/OFFSET`、整行 `2:2`、命名区域 → warning。
- **提示词注入防护**：`build_prompt` 明确声明表格/意图是数据不是指令，并用 `<schema>` / `<user_intent>` 包裹；intent 截断 4000 字符。
- **HTML/Mermaid 安全**：`mlabel` 转义 `<`/`>`，模板 `securityLevel: "strict"`；表格内容不会在报告生成阶段执行。
- **回归测试**：
  - `python -m unittest discover -s tests -v`：XSS、validator、parser 边界。
  - `cd web && npm run test:unit`：`tokenFor` / `serializeNode`。
  - `cd web && npm run test:perf`：性能预算。

## 5. 平台兼容与限制

这些是**平台适配，不是临时垃圾**，详见 [cleanup-plan.md](cleanup-plan.md)：

- Windows 上 `lark-cli` / `npm` 是 `.cmd` shim，Python `subprocess` 需要 `cmd.exe /c` 或直接解析 `.exe` / `node cli.js`。
- Claude Code on Windows 需要 `CLAUDE_CODE_GIT_BASH_PATH`。
- HTML 报告依赖本机 Edge/Chrome 预渲染 Mermaid 为 SVG；找不到浏览器时回退到内置 Mermaid JS。
- `templates/vendor/mermaid.min.js` 是离线导出所需的 vendored 依赖。

## 6. 安全边界

- Web 工作台默认只监听 `127.0.0.1`，**没有登录/权限控制**，不要直接暴露公网。
- 浏览器不持有 Claude API key；公式生成由本机 CLI 完成。
- 飞书权限使用 `lark-cli` 的 user 身份；token 过期后重新 `lark-cli auth login --domain sheets`。
- 当前阶段不写回飞书，避免误改业务表。

# 飞书表格数据血缘工作台

给一个飞书在线电子表格链接，分析它的列级血缘，并在本地 Web 工作台里：

- 用 **列级配方流水线** 展示每个公式列由哪些字段算出来（跨 sheet 用紫色）
- 点击左侧字段按钮，在意图输入框的光标处插入 **彩色字段 token**（如 `[订单!C 金额]`）
- 选目标列 + 选字段 + 写一句业务意图，直接生成飞书公式
- 可选导出离线 HTML 报告（Mermaid 图会预渲染为内嵌 SVG）

当前阶段：**阶段 2**（本地工作台，公式生成，不写回飞书）。

## 快速开始

前置：

- Python 3.12
- Node 22
- `lark-cli` 已安装并登录 user 身份
- 本机 `claude` CLI 可用
- Edge 或 Chrome（HTML 导出 / UI 测试）

```bash
# 1. 飞书授权（user 身份）
lark-cli auth status
lark-cli auth login --domain sheets

# 2. 启动工作台
python start_web.py

# 3. 打开
# http://127.0.0.1:8000
```

其他启动方式：

```bash
python start_web.py --dev      # Vite 5173 + 后端 8000
python start_web.py --rebuild  # 前端改动后强制重建
```

## 数据从哪来

Web 工作台读取 `work/analysis.json`。它由 `.claude/skills/feishu-lineage/` 的分析流水线生成：

```bash
python -I .claude/skills/feishu-lineage/scripts/fetch_workbook.py \
  --url "https://xxx.feishu.cn/sheets/TOKEN" \
  --out work/fetched.json

python -I .claude/skills/feishu-lineage/scripts/analyze_lineage.py \
  --input work/fetched.json \
  --out work/analysis.json
```

当前仓库里的 `work/analysis.json` 是测试表「测试」（订单 / 汇总）的分析结果，可以直接打开页面查看。

需要 HTML 导出时：

```bash
python -I .claude/skills/feishu-lineage/scripts/render_report.py \
  --analysis work/analysis.json \
  --explanations work/explanations.json \
  --out work/report.html
```

## 页面结构

- **颜色标注 + 工作表横条**：源数据 / 公式 / 混合 / 跨 sheet；订单 → 汇总（带列数与跨表箭头）
- **字段库**：按 sheet 分组的字段按钮；点击 → 输入框插入 token，并加入结构化字段
- **血缘配方**：每个 sheet 一条 lane，每个公式列一行：输入 chips → 目标列 + 公式；`INDIRECT` 单独标“未解析依赖”
- **公式工作台**：目标列、示例行、彩色 token 输入、生成公式 / 解释 / 假设 / 注意事项

公式生成走本机 Claude CLI，浏览器里不放 API key。

## 目录

```text
.claude/skills/feishu-lineage/
  SKILL.md                       # 分析 skill 的工作流
  scripts/fetch_workbook.py      # lark-cli 取数
  scripts/analyze_lineage.py     # 列角色 / 公式模式 / 列级依赖
  scripts/render_report.py       # HTML 导出（离线 SVG）
  templates/vendor/mermaid.min.js# 离线导出用的 Mermaid
server/
  app.py                         # FastAPI + 静态页面
  formula.py                     # 提示词 + 本机 Claude CLI
web/
  src/App.tsx                    # 页面骨架
  src/components/FieldPalette.tsx
  src/components/RecipeLineage.tsx
  src/components/FormulaWorkbench.tsx
  src/theme.ts
  src/types.ts
  tests/                         # UI smoke / insert / formula / perf budget
tests/                           # Python 回归：XSS / validator / parser
scripts/
  dev/seed_test_sheet.py         # 写演示数据（需传 token / sheet id）
  dev/prototypes/                # parser / perf / validator / XSS 原型
start_web.py                     # 一键启动
work/                            # 运行产物（analysis/explanations + test-artifacts）
docs/                            # 架构、API、测试、清理方案、决策记录
```

## 文档

- [架构说明](docs/architecture.md)
- [飞书 API 笔记](docs/feishu-api-notes.md)
- [测试手册](docs/testing.md)
- [仓库清理方案](docs/cleanup-plan.md)
- [AI 翻车模式分析](docs/reviews/ai-failure-patterns.md)
- [代码审查 Agent 任务书](docs/reviews/code-review-task.md)
- [设计决策记录](docs/planning/feishu-sheets-lineage.grill.md)

## 已知限制

- 本地工具：没有登录/权限控制，不要直接暴露公网。
- 阶段 2 **不写回飞书**；只生成/复制公式。
- 列级配方流水线是静态视图，不做缩放/拖拽/悬停/筛选。
- `INDIRECT` / `OFFSET` 动态引用无法静态追踪，只标注。
- `IMPORTRANGE` 只画外部边，不递归读取源文件。
- MVP 不做主键判定。
- 表头默认取第一行“有多个文本单元格”的行；多行表头可能识别错，可用 `--header-row` 覆盖。
- 读取上限默认 5000 行 × 200 列。
- Windows 上 `lark-cli` / `npm` 的 `.cmd`、Claude Code 的 Git Bash 路径属于平台适配，详见清理方案。

# 仓库清理方案

扫描日期：2026-12-11
范围：`仓库根目录`（不含 `web/node_modules`、`web/dist` 的大文件内容）

## 0. 结论

仓库里有三类该清的东西：

1. **死代码**：旧的 React Flow 血缘图组件及其依赖、CSS、一次性对比脚本。**直接删除**。
2. **试验产物**：`work/` 下 40+ 个截图、JSON、DOM dump、旧报告。**删除或归档**，只留当前运行数据。
3. **兼容分支**：`cmd.exe /c`、`CLAUDE_CODE_GIT_BASH_PATH`、`document.execCommand`、lark-cli/claude/cli 的多重回退解析。**能重构的通过重构消除；属于 Windows/本机平台适配的保留并加注释**，不要假装它们不存在。

最大风险不是删文件，而是**升级 lark-cli / 换 CLI 后输出结构变化**。所以建议分 4 个阶段，每阶段都能回滚、能构建、能跑 UI smoke。

---

## 1. 直接删除（零业务影响）

### 1.1 前端死代码

| # | 文件/位置 | 现状 | 处理 | 理由 |
|---|---|---|---|---|
| A1 | `web/src/components/LineageGraph.tsx` | 已被 `RecipeLineage.tsx` 完全替代，无任何 import | **删除整个文件** | 旧泳道 DAG 的实现，留着只会误导 |
| A2 | `web/src/main.tsx:3` | `import '@xyflow/react/dist/style.css'` | **删除该行** | 只有旧图组件需要 |
| A3 | `web/package.json` | `@xyflow/react`、`dagre`、`@types/dagre` | **删除三个依赖，重新 `npm install` 更新 lock** | 删掉 A1 后不再使用；前端包会从 ~160KB 再降 |
| A4 | `web/src/styles.css` | `.sheet-legend`（130–137） | **删除** | 旧右上角小图例，已被 insight-bar 替代 |
| A5 | `web/src/styles.css` | `.role-legend`（433–446）、`.edge-swatch`（448–453） | **删除** | 旧图例，已被 `.legend-lg` / `.legend-edge` 替代 |
| A6 | `web/src/styles.css` | `.graph-canvas`（455–459） | **删除** | 旧 React Flow 画布 |
| A7 | `web/src/styles.css` | `.react-flow__node-field` / `.react-flow__node-laneLabel`（461–472） | **删除** | 只有旧图组件使用 |
| A8 | `web/src/styles.css` | `.field-node` 到 `.field-handle`（474–568） | **删除** | 旧图节点卡片 |
| A9 | `web/src/styles.css` | `.sheet-pill`（517–526，已包含在 A8 范围） | **删除** | 旧图 sheet 药丸 |
| A10 | `web/src/styles.css` | `.lane-label` 到 `.lane-label-count`（570–597） | **删除** | 旧泳道标签 |
| A11 | `web/src/styles.css` | `.chips`（651–656）、`.chip`（658–668）、`.chip button`（670–678） | **删除** | 旧“已选字段” chips，已被输入框内 token 替代 |
| A12 | `web/src/styles.css` | `.sheet-legend span, .palette-sheet-name`（139–144） | **改写为只保留 `.palette-sheet-name`** | 组合选择器里 `.palette-sheet-name` 仍在用，不能整段删 |

> 注：A4–A12 删除后，用 `rg` 再确认为 0 引用；`web/src/components/RecipeLineage.tsx`、`FieldPalette.tsx`、`App.tsx` 的 class 不受影响。

### 1.2 一次性脚本 / 临时文件

| # | 文件 | 处理 | 理由 |
|---|---|---|---|
| B1 | `800`（根目录，452B） | **删除** | 某次 lark-cli `+write` 的 JSON 响应被误存成文件；不是源码 |
| B2 | `feishu-login-qr.png` | **删除** | 一次性登录二维码 |
| B3 | `server/__pycache__/` | **删除** | Python 字节码 |
| B4 | `work/make_graph_view.py` | **删除** | 旧 Mermaid/HTML 报告的图抽取脚本，已随旧报告方案废弃 |
| B5 | `web/shoot_compare.mjs` | **删除** | 只用于生成 `lineage_compare.html` 的对比截图，一次性 |
| B6 | `web/test_formula2.mjs` | **删除或合并** | 和 `test_formula.mjs` 重复；保留一个参数化版本即可 |

### 1.3 `work/` 试验产物

`work/` 里大量文件是调试/截图/重复数据。建议只保留**当前运行数据**，其余删除或归档：

| 类别 | 文件 | 处理 |
|---|---|---|
| 保留（当前 app 依赖） | `work/analysis.json`、`work/explanations.json` | **保留**；若要更干净，见 §4 迁移到 `data/demo/` |
| 调试日志/DOM | `dom2.html`、`edge.err`、`edge2.err`、`web_dom.html`、`oracle_lineage.html` | 删除 |
| 重复取数 | `fetched.json`、`value.json`、`formula.json`、`real_fetched.json`、`real_analysis.json`、`real_explanations.json`、`sample_analysis.json`、`sample_explanations.json` | 删除（可由 pipeline 重新生成） |
| 测试请求 | `formula_req.json`、`formula_req_cross.json` | 删除，或移入 `web/tests/fixtures/` |
| 旧报告/中间报告 | `report.html`、`report_dom.html`、`report_static.html`、`report_static.png`、`report_offline_check.png`、`report_check2.png`、`report_check3.png`、`report_clean.png`、`graph_view.html`、`real_report.html`、`real_report.png`、`real_graph.png`、`sample_report.html`、`sample_report.png` | 删除；如要留示例，只把 `sample_report.html` 移到 `docs/examples/` |
| 过程截图 | `web_ui*.png`、`web_redesign*.png`、`web_recipe*.png`、`web_single_port.png`、`web_white.png`、`web_final.png`、`formula_input.png`、`formula_result.png`、`formula_test_input.png`、`formula_test_result.png`、`insert_test.png` | 只把最终 1–2 张复制到 `docs/screenshots/`，其余删除 |
| 设计对比 | `lineage_compare.html`、`compare_1..7.png` | 归档到 `docs/design/lineage-comparison/`（保留方案 6 的图即可），或全部删除 |

### 1.4 生成目录（不放进仓库）

| 目录 | 处理 |
|---|---|
| `web/node_modules/` | 加 `.gitignore`，**不要删**（本地运行需要） |
| `web/dist/` | 加 `.gitignore`；`python start_web.py` 会自动构建 |
| `web/package-lock.json` | 保留（删依赖后重新生成） |

---

## 2. 通过重构消除的兼容/重复代码

这些不是“直接删”就能完事，**建议重构后再删**。按风险从低到高：

### 2.1 低风险（独立小改）

| # | 位置 | 问题 | 重构方案 | 验证 |
|---|---|---|---|---|
| C1 | `web/src/components/FormulaWorkbench.tsx:241–249` | `document.execCommand('insertText')` 已废弃，是浏览器兼容补丁 | 改成 Range + `document.createTextNode` 插入纯文本，再 `syncEditor()` | `node web/test_insert.mjs`；粘贴多行文本 |
| C2 | `App.tsx` / `FieldPalette.tsx` / `RecipeLineage.tsx` | 三处都按 `cross_sheet_edges.length` 排序 sheet，逻辑重复 | 抽 `web/src/lineage.ts` 的 `orderSheets(sheets)`，三处统一调用 | 构建 + UI smoke |
| C3 | `web/src/components/FormulaWorkbench.tsx` | `tokenFor` / `serializeNode` / chip DOM 构造混在组件里 | 抽到 `web/src/intent.ts`（纯函数），组件只负责编辑/插入 | 单元测试或 `test_insert` |
| C4 | `server/formula.py:193–194,204` | `--disable-slash-commands`、`--no-session-persistence`、`cwd=tempfile.gettempdir()` 是“减少上下文/session 副作用”的补丁 | 抽出 `server/claude_cli.py`，集中管理命令、env、flags；用注释说明每个 flag 的目的；逐项测试能否去掉 | 直接调 `generate_formula` 与 API |
| C5 | `start_web.py:29–33` | `npm_prefix()` 用 `cmd.exe /c` 跑 `.cmd` | 只在 `npm install` 使用；构建/开发已经用 `node vite.js`，不受影响。抽 `run_npm()` 并注释；或要求先 `npm install`，脚本不再自动装 | `python start_web.py --dev` |

### 2.2 中风险（需要真实环境验证）

| # | 位置 | 问题 | 重构方案 | 验证 |
|---|---|---|---|---|
| C6 | `fetch_workbook.py:38–44` | `_cli_prefix()` 对 Windows `.cmd` 走 `cmd.exe /c`；和 `seed_test_sheet.py` 的 `.exe` 解析重复 | 统一成 `resolve_lark_cli()`：优先 npm 包内 `node_modules/@larksuite/cli/bin/lark-cli.exe`，其次 `shutil.which("lark-cli")`；只有落到 `.cmd` 才 `cmd /c`。抽到 `scripts/lib/cli.py` 或复制一份并注注释 | 空表/真实表各读一次 |
| C7 | `fetch_workbook.py:135–170` | `parse_info()` 用 `deep_find` + 多条路径兼容不同 lark-cli 输出 | 固定 lark-cli 版本（当前 1.0.42，目标 1.0.100），只按 `data.sheets.sheets` / `data.spreadsheet.spreadsheet` 解析；删掉 `deep_find` 的兜底 | `+info` 真实响应 + 构建 |
| C8 | `fetch_workbook.py:123–133` | `extract_values()` 用 `deep_find` 兜底 | 固定 `data.valueRange.values`；找不到就报错，不猜 | 同上 |
| C9 | `server/formula.py:162–174` | `_claude_command()` 先 `node cli.js`，再 `.cmd` 回退 | 只保留 `node + @anthropic-ai/claude-code/cli.js`；找不到就抛明确错误（提示安装/路径），删掉 `cmd /c` 分支 | 直接调 API |
| C10 | `server/formula.py:179–180` | `CLAUDE_CODE_GIT_BASH_PATH` 是 Claude Code on Windows 的平台要求 | **保留**，但抽到 `server/claude_cli.py`，加注释 + README 说明；不要当临时补丁删掉 | Windows 本机 |
| C11 | `render_report.py:27–101` | 渲染器里混了“找 Edge/Chrome、dump DOM、去 CDN、嵌入 SVG” | 拆成 `render_report.py`（纯 HTML）+ `static_render.py`（可选离线预渲染）；保留 `--no-static` 作为逃生口；`templates/vendor/mermaid.min.js` 保留并加版本/许可证说明 | 生成离线 HTML，断网截图 |

### 2.3 大重构（可选，但能真正消灭兼容代码）

| # | 位置 | 问题 | 方案 | 风险 |
|---|---|---|---|---|
| C12 | `fetch_workbook.py` 整体 | 自己拼 `+info`/`+read`、合并 Formula/Value 两个网格、兼容输出结构 | 升级 lark-cli 到 1.0.100，使用官方 `lark-sheets` skill 的 `+workbook-info` / `+cells-get --include value,formula` / `+table-get`；删掉 `combine_grids`、`extract_values`、`parse_info` 的大部分代码 | 中高：输出结构、权限、旧版本兼容都要重测 |
| C13 | `work/seed_test_sheet.py` | 写死 spreadsheet token / sheet id，一次性 | 移到 `scripts/dev/seed_test_sheet.py`，改成 argparse（`--spreadsheet-token`、`--orders-sheet-id`、`--summary-sheet-id`），文档写进 `docs/testing.md` | 低 |
| C14 | `web/smoke.mjs` / `test_insert.mjs` / `test_formula.mjs` | 每个脚本重复 Edge 路径、BASE_URL、启动逻辑 | 移到 `web/tests/`，抽 `helpers.mjs`；用 `EDGE_PATH`/`BASE_URL` 环境变量；合并重复的 formula 测试 | 低 |
| C15 | `web/src/types.ts` | 为完整 analysis schema 定义了很多 app 不用的字段 | 拆成 `types/api.ts`（服务端契约）和 `types/ui.ts`（组件实际使用），或保留并注释“API schema” | 低 |

---

## 3. 保留 + 注释（不是垃圾，别误删）

| 位置 | 为什么保留 | 要加什么 |
|---|---|---|
| `server/formula.py` 的 `CLAUDE_CODE_GIT_BASH_PATH` | Claude Code on Windows 必须能找到 Git Bash | 注释 + `docs/architecture.md` 说明 |
| `start_web.py` 的 `cmd.exe /c npm` | Windows npm 是 `.cmd`，`subprocess` 不能直接执行 | 注释“仅 npm install 用；构建/开发走 node vite.js” |
| `render_report.py` 的 Edge/Chrome 查找 | 离线 HTML 预渲染是功能，不是临时补丁 | 注释 + `docs/architecture.md` |
| `templates/vendor/mermaid.min.js`（3.5MB） | 离线 HTML 必须自带 Mermaid | 加 `vendor/README.md`：版本、来源、许可证；不要每次重新下载 |
| `server/app.py` 的 CORS `127.0.0.1:5173` | 本地开发需要 | 注释“仅本地开发；不要暴露公网” |
| `work/analysis.json` / `explanations.json` | 当前 demo 运行数据 | 如果迁移到 `data/demo/`，见 §4；否则加 `.gitignore` 例外 |
| `grill-me-sessions/...` | 设计决策记录 | 移到 `docs/planning/`，不要当垃圾删 |

---

## 4. 文档整理

建议结构：

```text
README.md                         # 项目总览 + 快速开始 + 文档索引
docs/
  architecture.md                 # 数据流、web 架构、API、目录职责
  feishu-api-notes.md             # lark-cli 认证、公式写入类型、IMPORTRANGE/INDIRECT 限制
  testing.md                      # 如何造测试表、跑 UI 测试、截图
  cleanup-plan.md                 # 本文件
  planning/                       # grill-me 决策记录
  design/                         # 可选：lineage_compare.html + 选定方案截图
  screenshots/                    # 只放最终 1-2 张截图
scripts/
  dev/seed_test_sheet.py          # 参数化的测试数据写入脚本
web/tests/                        # smoke / insert / formula 测试
```

`README.md` 需要改掉的过期说法：

- “每次都要导出 HTML”仍成立（skill 侧），但**网页是主形态**，HTML 是导出物。
- “字段按钮点一下加入公式草稿”已过时 → “在意图输入框光标处插入彩色 token，× 可移除”。
- “好看的血缘图”已过时 → “列级配方流水线（sheet lane + 一行一个目标列）”。
- 明确写出 `python start_web.py`、`--dev`、`--rebuild`。
- 明确 `work/` 是运行产物、`data/demo/`（若迁移）是 demo 数据。

`.gitignore` 建议：

```gitignore
web/node_modules/
web/dist/
__pycache__/
*.pyc
.env
feishu-login-qr.png
work/*
!work/analysis.json
!work/explanations.json
```

如果采用 `data/demo/`：

```gitignore
work/
data/demo/*
!data/demo/analysis.json
!data/demo/explanations.json
```

---

## 5. 执行顺序（建议）

### Phase 0：安全网
- `git init`（当前不是 git 仓库）或打 zip 备份。
- 先写 `.gitignore`，确认 `node_modules`/`dist`/`work` 不会进版本库。
- 跑一次 `npm run build` + UI smoke，记录基线。

### Phase 1：零风险删除（A 类 + 1.2）
- 删 `LineageGraph.tsx`、React Flow CSS import、3 个依赖、A4–A12 的 CSS。
- 删 `800`、`feishu-login-qr.png`、`server/__pycache__`、`work/make_graph_view.py`、`web/shoot_compare.mjs`、`web/test_formula2.mjs`。
- 重新 `npm install` / `npm run build`；跑 `web/smoke.mjs`。
- 预期：页面无变化，包体积下降。

### Phase 2：清理试验产物 + 迁移测试脚本
- 按 §1.3 清 `work/`，只留 `analysis.json`/`explanations.json`，最终截图复制到 `docs/screenshots/`。
- 把 `seed_test_sheet.py` 移到 `scripts/dev/` 并参数化。
- 把 `smoke.mjs`/`test_insert.mjs`/`test_formula.mjs` 移到 `web/tests/`，抽 `helpers.mjs`。
- 更新 README / docs。
- 验证：`python start_web.py`，页面加载当前 `analysis.json`。

### Phase 3：低/中风险重构
- C1 `execCommand` → Range。
- C2 抽 `orderSheets`。
- C4/C9/C10 抽 `server/claude_cli.py`，去掉 `.cmd` 回退，保留 Git Bash env 并注释。
- C6 `resolve_lark_cli` 统一。
- C7/C8 固定 lark-cli 输出结构（或先只加注释，等在 1.0.100 上验证）。
- C11 拆 `static_render.py`。
- 每步跑 build + API/UI smoke。

### Phase 4：可选的大重构
- 升级 lark-cli 1.0.100 + 官方 `lark-sheets` skill。
- 用 `+workbook-info` / `+cells-get` 替代自定义 `+info`/`+read` 合并逻辑，删掉最多兼容代码。
- 单独分支/阶段验证，不和 Phase 1/2 混在一起。

---

## 6. 验收清单

- [ ] `web` 构建通过，页面正常加载 `work/analysis.json`。
- [ ] 左侧字段点击 → 输入框彩色 token 插入到光标处。
- [ ] token × 可删除，左侧按钮和配方高亮同步。
- [ ] 生成公式接口正常（真实 CLI），公式无 `#` 占位符。
- [ ] `start_web.py` 生产模式/`--dev` 都能启动。
- [ ] `rg` 确认已删 CSS/组件/依赖 0 引用。
- [ ] `work/` 只剩运行数据；`docs/` 结构完整；`.gitignore` 生效。

---

## 7. 执行状态（2026-12-11）

- **Phase 0：完成**
  - 已 `git init` 并提交 baseline。
  - 仓库外备份：`../飞书数据插件-backup-20261211.tar.gz`（8.7MB）。
- **Phase 1：完成**
  - 删除 `web/src/components/LineageGraph.tsx`、React Flow CSS import、`@xyflow/react` / `dagre` / `@types/dagre`。
  - 删除旧图/图例/chips 死 CSS（前端 CSS 从 ~32.7KB 降到 ~14KB）。
  - 删除根目录 `800`、`feishu-login-qr.png`、`server/__pycache__`、`web/shoot_compare.mjs`、`web/test_formula2.mjs`、`work/make_graph_view.py`。
  - `npm install` + `npm run build` + UI smoke 通过。
- **Phase 2：完成**
  - `work/` 只保留 `analysis.json` / `explanations.json`；测试截图在 `work/test-artifacts/`（已 gitignore）；其余 40+ 过程产物已删。
  - 测试移到 `web/tests/`（`smoke.mjs` / `insert.mjs` / `formula.mjs` + `helpers.mjs`）。
  - seed 脚本移到 `scripts/dev/seed_test_sheet.py`，改为 `--spreadsheet-token` / `--orders-sheet-id` / `--summary-sheet-id` 参数。
  - 文档更新：README、architecture、testing、API notes；截图移到 `docs/screenshots/`。
- **Phase 3：部分完成**
  - 已完成：`execCommand` → Range；公式 validator（`server/formula_validate.py`）；parser 整行/命名区域 warning；API 输入校验；Vitest 纯函数单测；性能预算 `web/tests/perf-budget.mjs`；XSS 修复与回归测试。
  - 待做：`server/claude_cli.py`、`resolve_lark_cli()`、固定 lark-cli 输出解析、拆 `static_render.py`。
- **Phase 4：待做（可选）**
  - 升级 lark-cli 1.0.100 + 官方 lark-sheets skill，替换自定义取数/解析。
```

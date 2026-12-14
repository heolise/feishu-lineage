# 代码审查 Agent 任务书

> 历史记录（2026-12-11）。文中提到的 `server/`、`fetch_workbook.py`、`analyze_lineage.py` 等路径已在后续清理中删除，保留作审查记录。

> 直接复制下面“任务提示词”给代码审查 Agent。背景资料见 [ai-failure-patterns.md](ai-failure-patterns.md)。

## 一、任务提示词（可直接使用）

```text
你是本仓库的代码审查 Agent。仓库：仓库根目录

目标：找出会在真实使用中导致【错误公式 / 错误血缘 / XSS / CLI 失败 / 性能退化 / 测试假通过】的问题，而不是泛泛的代码风格意见。

硬性要求：
1. 每个 finding 必须包含：严重级别（P0/P1/P2）、file:line、一句话结论、可复现输入/步骤、实际结果 vs 期望结果、影响面、置信度（CONFIRMED/PLAUSIBLE）、建议修复方向、应补的回归测试。
2. 先跑现有 fixture 和测试，再下结论。没有证据的怀疑标 PLAUSIBLE，不要伪装成 CONFIRMED。
3. 不把命名/格式/个人偏好当 finding；不提议与本任务无关的大重构。
4. 重点检查下面“高风险面”。每个高风险面至少给出一个具体测试/复现，而不是“建议增加测试”。
5. 不要直接改代码；先输出 findings + 开放问题 + 分批建议。用户确认后再落地。

输出顺序：
A. P0 findings（安全/错误数据/生成阶段执行不可信代码）
B. P1 findings（兼容性/交互状态/性能/错误处理）
C. P2 findings（测试质量/重复逻辑/文档漂移）
D. 开放问题与需要用户拍板的点（每项带推荐）
E. 建议的 3-4 个修复批次（每批范围、验证命令、风险）
```

## 二、系统上下文

- 分析链路：`lark-cli` 取数 → `fetch_workbook.py` → `analyze_lineage.py` → `work/analysis.json` → Web 工作台。
- Web：React 18 + Vite；`server/app.py`（FastAPI）；`server/formula.py` 调本机 Claude CLI。
- 当前主界面：颜色/工作表横条 + 字段库 + 列级配方流水线 + 公式工作台（contenteditable token）。
- 当前演示数据：`work/analysis.json`（测试表：订单 / 汇总）。
- 已执行清理：删除旧 `LineageGraph.tsx`、React Flow/dagre、死 CSS、`work/` 过程产物；测试移到 `web/tests/`。

## 三、高风险面与审查问题

### P0-1 HTML 报告 XSS（已确认）

- 位置：`.claude/skills/feishu-lineage/scripts/render_report.py:118` `mlabel()`；`.claude/skills/feishu-lineage/templates/report_template.html:109` `securityLevel: "loose"`。
- 已复现：字段名 `</div><script>document.title="XSS-EXECUTED"</script>` → CDN 报告打开时执行；静态报告在 Edge 预渲染阶段执行，`title` 变成 `XSS-EXECUTED`。
- 原型：`scripts/dev/prototypes/make_xss_fixture.py`，输出 `work/prototypes/xss_analysis.json`、`xss_report_cdn.html`、`xss_report_static.html`。
- 审查问题：
  1. `mlabel` 还漏了哪些字符（`<`/`>`/单引号/反斜杠/换行）？
  2. `securityLevel: "loose"` 降到 `strict` 后，节点标签/换行/外部 URL 是否还能正常显示？
  3. 静态预渲染是否应显式禁止脚本执行（例如临时 CSP、禁 JS 的渲染模式）？
  4. 其他把表格文本塞进 HTML 的位置（sheet title、URL、formula pattern）是否都 `esc`？
- 验收：恶意 fixture 生成的 HTML 不含可执行 `<script>`；静态/非静态都不执行；正常报告图仍可读。

### P0-2 生成公式的契约与验证

- 位置：`server/formula.py:62` `build_prompt`、`:151` `_extract_json`、`:162` `_claude_command`、`:176` `call_claude`、`:217` `generate_formula`。
- 历史 bug：提示词用归一化 `=...A#...`，模型输出 `A#`；已改为 `example_formula` 并加“禁止 #”要求，但没有回归测试。
- 审查问题：
  1. 模型返回 markdown fence、多个 JSON、前后解释、超长文本时，`_extract_json` 会不会错误截取？
  2. 返回 `ok: true` 但 `formula` 为空、不是 `=` 开头、含 `#`、引用不存在的 sheet/column，会发生什么？
  3. `fields` 里的 sheet/column 是否校验存在？`target` 是否校验？
  4. 提示词是否包含“用户意图”里的 token、表格字段名；是否可能 prompt injection？
  5. CLI 失败/超时/空输出时，前端展示是否可理解？返回的 `prompt` 是否可能泄漏敏感内容（本地工具可接受，但要有边界）？
- 原型：`scripts/dev/prototypes/validate_formula.py` 已验证：
  - 合法公式零错误；
  - `=A#` 可识别；
  - `订单!Z` 未知列可识别；
  - `'不存在'!B:B` 目前只是 warning（是否该升级为 error 待拍板）；
  - `INDIRECT`、`2:2` 可识别为 warning。
- 验收：后端在返回前跑 validator；`#`/未知列/非法 target 至少阻止返回；未知 sheet 按拍板结果处理；有回归 fixture。

### P0-3 公式解析边界

- 位置：`.claude/skills/feishu-lineage/scripts/analyze_lineage.py`（`parse_formula_refs` / `parse_ref_columns` / `normalize_formula` / `find_cycles`）。
- 原型：`scripts/dev/prototypes/gen_parser_edge.py` → `work/prototypes/parser_edge_fetched.json`。
- 已验证正确：带空格 sheet `'订单 明细'`、带单引号 sheet `'Bob''s 表'`、字符串里的 `"A1"` 不误判、整列 `C:C`、数组公式、VLOOKUP、IMPORTRANGE 外部引用、循环引用。
- 已知不足：
  1. 整行 `=SUM(2:2)` 被警告成“命名区域或常量”，提示不准确。
  2. 命名区域 `=SUM(MyRange)` 只给笼统 warning，没有列出“未解析名称”。
  3. `INDIRECT("订单!C2")` 里的字符串被移除，只标 dynamic；是否可以进一步提取内部地址作提示（非依赖）？
  4. `normalize_formula` 是否会把字符串里的内容也改动？（原型里 `"A1"` 保留，但需要单测锁定）
- 验收：新增 parser fixture 测试；整行/命名区域 warning 精确；不得出现“字符串里的 A1 被当成依赖”。

### P1-1 contenteditable 交互状态

- 位置：`web/src/components/FormulaWorkbench.tsx:31` `serializeNode`、`:104` `syncEditor`、`:183` `insertFieldToken`、`:218` `useImperativeHandle`、`:247` `document.execCommand`。
- 审查问题：
  1. `useImperativeHandle(..., [])` 里的闭包是否捕获旧 `syncEditor`/`tokenFor`/`onFieldsChange`？当前依赖 refs，但需要验证。
  2. 在 token 前/中/后输入、删除、全选、换行、粘贴多行时，`serializeNode` 生成的 intent 是否正确？是否会把 × 按钮文本带进去？
  3. `range.deleteContents()` 替换选中文本时，chip/space 的插入顺序是否稳定？
  4. `document.execCommand` 粘贴在 Edge/Chrome 是否都可用？改成 Range 后是否保留 undo/光标？
  5. 同一个字段插入两次、删除一个 token，`fields` 去重和左侧高亮是否正确？
- 测试：`web/tests/insert.mjs`；建议加 `serializeNode` 纯函数单测和更多键盘/粘贴场景。

### P1-2 lark-cli / 输出兼容

- 位置：`.claude/skills/feishu-lineage/scripts/fetch_workbook.py:38` `_cli_prefix`、`:70` `deep_find`、`:123` `extract_values`、`:135` `parse_info`。
- 审查问题：
  1. `.cmd` 走 `cmd.exe /c` 时，URL/JSON/参数里的引号、`&`、空格是否安全？会不会被 cmd 改写？
  2. `parse_info` 的多路径/deep_find 是否会在 lark-cli 版本变化时静默取错 sheet？
  3. `extract_values` 拿不到 `data.valueRange.values` 时 deep_find 可能取到别的 `values`；是否应该直接报错？
  4. `cell_text` 对 rich text / error / date / mention 的归一化是否会丢值？
  5. 两遍读（Formula + UnformattedValue）在 5000×200 时的调用量/限流是否可接受？
- 验收：固定 lark-cli 版本/输出 fixture；加错误路径测试；大表读取有上限/警告。

### P1-3 API 错误处理与输入校验

- 位置：`server/app.py:54` `/api/analysis`、`:62` `/api/formula/generate`。
- 审查问题：
  1. `analysis.json` 损坏/缺字段时，前端会怎么崩？后端是否应 422/500 明确错误？
  2. `FormulaRequest` 的 target/fields 是否校验存在？非法 sheet/column 会在 `build_prompt` 抛 500，前端只看到字符串。
  3. `except Exception` 返回 `str(exc)` 是否会泄漏本地路径/堆栈？本地工具可接受，但要有统一错误格式。
  4. CORS 只允许 5173；生产 8000 同源没问题。是否有误暴露风险？
- 验收：非法请求返回结构化错误；前端能显示“哪个字段不存在”；不 500 裸字符串。

### P1-4 性能与规模

- 实测（Playwright，`scripts/dev/prototypes/gen_large_analysis.py` + `perf-large.mjs`）：
  - 200 列：354ms / 3,295 DOM / 150 行 / 8,766px / 5.1MB。
  - 600 列：428ms / 10,120 DOM / 500 行 / 26,450px / 8.6MB。
  - `build_prompt`：40 列 1,072 字符；60 列 1,352 字符。
- 审查问题：
  1. 2000 列/1000 行时 DOM/内存/首屏是否仍可接受？没有 virtualization/cap。
  2. `syncEditor` 每次输入全量遍历 DOM，长意图是否卡顿？是否需要 debounce？
  3. `call_claude` 每个请求起一个 CLI 进程；并发点击会不会起多个？是否需要互斥/队列？
  4. 报告内联 3.5MB Mermaid，是否应改为按需加载/外部文件？
- 验收：给 600/1000/2000 列设性能预算；超阈值有提示/折叠/分页；有 perf smoke。

### P2-1 测试质量

- 现状：`web/tests/*.mjs` 只打印结果，不断言；依赖真实 Feishu + Claude；`perf-large.mjs` 依赖临时大 JSON。
- 审查问题：
  1. 哪个断言能证明“公式正确”而不是“出现了 .formula-box”？
  2. 能否 mock Claude CLI 返回固定 JSON，做 API 单测？
  3. parser/validator/serializeNode 是否应有纯函数单测？
- 验收：确定性单测 + mock API 测试 + 少量真实 smoke。

### P2-2 重复逻辑 / 文档

- `App.tsx`、`FieldPalette.tsx`、`RecipeLineage.tsx` 三处按 `cross_sheet_edges.length` 排序。
- `server/formula.py` 兼容逻辑与 `fetch_workbook.py`/`start_web.py` 的平台适配还没集中。
- README/docs 已更新，但 Phase 3 兼容重构未做。
- 验收：抽 `orderSheets`；兼容逻辑集中并注释；文档与代码一致。

## 四、开放问题（需要用户拍板）

| # | 问题 | 推荐 | 原型数据 |
|---|---|---|---|
| 1 | HTML 报告 XSS 怎么修 | `mlabel` 转义 `<`/`>` + Mermaid `securityLevel:"strict"` + XSS 回归 fixture；P0 立即修 | 已复现两版都执行脚本 |
| 2 | 生成公式是否加 validator | 加；`#`/未知列/非法 target 直接拒绝，未知 sheet/动态/整行 warning | `validate_formula.py` 已验证 7 类 |
| 3 | 未知 sheet 算 error 还是 warning | 建议 error（引用了不存在的表，公式必错） | 当前只 warning |
| 4 | 性能阈值 | 600 列当前可接受；设 1000 列/2000 列预算，超阈值提示 | 600 列 428ms/10k DOM |
| 5 | 兼容重构范围 | 先做 `server/claude_cli.py` + `resolve_lark_cli()`；lark-cli 升级单独 Phase 4 | 历史多次踩坑 |
| 6 | 测试策略 | 单测 parser/validator/serialize + mock Claude；真实 smoke 仅验收 | 首个 formula 测试曾 120s 超时 |

## 五、建议分批落地

### Batch 1（P0，小步）
- 修 XSS：`mlabel` 转义 + `securityLevel:"strict"` + XSS fixture 回归。
- 加公式 validator：`#`/未知列/非法 target 拒绝；未知 sheet/动态/整行 warning。
- 补 `server/formula.py` 的单测/fixture（合法、`A#`、未知列、未知 sheet）。
- 验证：`npm run build`、`pytest`/脚本 fixture、`npm run test:formula`、报告 XSS fixture。

### Batch 2（P1，正确性）
- parser 边界：整行/命名区域 warning 精确；加 parser fixture 测试。
- API 输入校验/错误格式；前端显示具体字段错误。
- prompt 注入分隔/角色说明。
- 验证：parser fixture + 非法 API 请求 + 正常生成。

### Batch 3（P1，交互/性能）
- `execCommand` → Range；`serializeNode`/`tokenFor` 抽纯函数 + 单测。
- `syncEditor` debounce；性能预算 smoke（600/1000 列）。
- 验证：insert 测试扩展（前/中/后/粘贴/删除）+ perf harness。

### Batch 4（P2，兼容/文档）
- `server/claude_cli.py`、`resolve_lark_cli()`、固定 lark-cli 解析、拆 `static_render.py`。
- 抽 `orderSheets`；文档最终对齐。
- 验证：Windows 本机真实 CLI + 空表/真实表 + build/smoke。

## 六、给审查 Agent 的边界

- 不修改 `work/` 下的原型产物（它们是证据）。
- 不在 Batch 1 混入大规模重构。
- 不把“用户偏好/命名/格式”当 P0。
- 每个 finding 必须能落到一个测试或一个复现命令。
- 安全 finding（XSS/prompt injection）即使本地工具也要报，但标注威胁模型。

---

## 七、执行状态（2026-12-11）

### Batch 1：完成
- `mlabel` 转义 `<`/`>`，Mermaid `securityLevel: "strict"`。
- XSS 回归：`tests/test_render_report.py`；恶意字段名不再执行，静态报告标题保持正常。
- 新增 `server/formula_validate.py`：
  - 请求校验：目标 sheet/列、字段 sheet/列不存在 → 422。
  - 公式校验：`#` 占位符、未知列、未知 sheet → 拒绝；`INDIRECT/OFFSET`、整行、命名区域 → warning。
- `server/formula.py` 在返回前跑 validator；前端显示拒绝原因和模型公式。
- 测试：`python -m unittest discover -s tests -v` 通过（48 个，含插件请求桥/API/可选 sheet/新目标列）。

### Batch 2：完成
- parser 边界：整行 `2:2`、命名区域 `MyRange` 精确 warning；不再把函数名截断误报为命名区域。
- `tests/test_parser_edge.py` 覆盖带空格/单引号 sheet、字符串里的 A1、IMPORTRANGE、循环引用、数组公式、VLOOKUP。
- API 输入校验 + 结构化 422 错误。
- prompt 注入防护：顶部数据/指令分离提示、`<schema>` / `<user_intent>` 包裹、intent 截断 4000 字符。

### Batch 3：完成
- `document.execCommand` 粘贴 → Range + text node；`web/tests/insert.mjs` 增加粘贴测试。
- `tokenFor` / `serializeNode` 抽到 `web/src/intent.ts`；Vitest + jsdom 单测。
- `web/tests/perf-budget.mjs`：加载 < 2.5s、DOM < 30k、heap < 100MB、页面高度 < 40,000px。
- 验证：`npm run test:unit`、`npm run test:insert`、`npm run test:perf`、`npm run test:formula` 均通过。

### Batch 4：待做
- `server/claude_cli.py`、`resolve_lark_cli()`、固定 lark-cli 输出解析、拆 `static_render.py`。
- 抽 `orderSheets`；文档最终对齐。

# AI 历史翻车模式分析

> 历史记录（2026-12-11）。文中提到的 `server/`、`fetch_workbook.py`、`analyze_lineage.py` 等路径已在后续清理中删除，保留作事故复盘。

范围：`git log`（baseline / cleanup / token UI / docs 四个提交）+ 本轮完整对话 + 当前代码。
结论：AI 最容易翻车的不是算法本身，而是 **需求表示、跨系统契约、平台兼容、交互状态** 四类边界。

## 1. 需求与表示：先写实现，后确认“要什么表示”

| 现象 | 证据 | 代价 |
|---|---|---|
| 先做了静态 HTML 报告，用户说“我也不是要报告” | 对话；`work/report.html` 方案 | 整体返工到 Web |
| 血缘图迭代 3 次：按 sheet 纵向堆叠 → 全局 DAG → 泳道 DAG，仍被说“不直观” | 对话；`LineageGraph.tsx` 已删除 | 多轮布局/CSS/交互返工 |
| 主键、源数据列、表头、输出格式、是否交互，多次来回确认 | 对话；`docs/planning/...grill.md` | 需求不稳定，代码反复改 |

**Guardrail**：先做 2–3 个低成本可视原型（这次最后做了 `lineage_compare.html`），确认表示方式后再写生产实现。不要用“先做出来再说”代替需求确认。

## 2. 跨系统契约：最容易被“看起来对”骗过去

| 现象 | 证据 | 根因 |
|---|---|---|
| 写公式用普通字符串 `"=C2*D2"`，实际存成文本 | [feishu-api-notes.md](../feishu-api-notes.md)；`scripts/dev/seed_test_sheet.py` 注释 | 飞书 API 要求 `{"type":"formula","text":"=..."}` |
| 提示词用了归一化公式 `=SUMIF(...A#...)`，模型直接输出 `A#` | 第一次 `test_formula` 输出；`server/formula.py` 已改为 `example_formula` | 把“给模型看的模式”和“给模型抄的示例”混了 |
| lark-cli 输出结构/编码/`.cmd` 引号问题 | `fetch_workbook.py` 的 `deep_find`、`_cli_prefix`；`800` 误存文件 | 多版本输出 + Windows shim + stdout 编码 |
| Claude 输出可能带 markdown fence、JSON 外文字、偶发超时 | `server/formula.py` `_extract_json`、`call_claude(timeout=180)` | 把 LLM 当稳定 API 用 |

**Guardrail**：
- 所有外部输入（lark-cli / LLM / 用户粘贴）都过一层显式 contract + fixture test。
- 生成公式后加 validator（见原型 `validate_formula.py`）：`#`、未知列直接报错；未知 sheet、动态引用、整行引用至少警告。
- 不要把归一化模式直接放进“可抄”的提示词里。

## 3. 平台兼容：补丁本身不是错，没测试/没隔离才是

| 现象 | 证据 | 风险 |
|---|---|---|
| Windows `lark-cli`/`npm` 是 `.cmd`，Python 需要 `cmd.exe /c` | `fetch_workbook.py:38-44`、`start_web.py:29-33` | 引号/JSON 被 cmd 改写 |
| Claude Code on Windows 需要 Git Bash 路径 | `server/formula.py:179-180` | 缺环境变量直接失败 |
| HTML 报告依赖 Edge/Chrome + Mermaid CDN | `render_report.py:27-101`、`report_template.html` | 预渲染偶发挂起/需要联网 |
| **HTML 报告 XSS** | 原型 `work/prototypes/xss_report_cdn.html` / `xss_report_static.html` | 恶意字段名在报告打开/生成时执行 JS；静态版 `title` 被改成 `XSS-EXECUTED` |

**Guardrail**：
- 兼容分支集中到一个 `*_compat`/`claude_cli.py` 文件，附注释和真实环境测试；不要散落在业务逻辑里。
- **所有来自表格/用户的文本，进入 HTML/Mermaid 前必须转义 `<`/`>`/引号**；Mermaid 用 `securityLevel: "strict"`。
- 静态报告生成视为“处理不可信输入”，不能在生成阶段执行表格内容。

## 4. 前端交互状态：contenteditable 是 bug 温床

| 现象 | 证据 | 根因 |
|---|---|---|
| React Flow 自定义节点没放 `<Handle>`，边完全不渲染 | 历史 `LineageGraph.tsx`；已删除 | 库的隐式契约 |
| 卡片高度小于内容高度，字段名/角色重叠 | 历史截图；`NODE_H` 调整 | 固定高度 + 动态文本 |
| “已选字段” chips 和输入框 token 重复 | 用户反馈“有点多余” | 同一状态两份表示 |
| `innerText` 因 `inline-flex` 产生假换行；序列化要排除 × 按钮 | `FormulaWorkbench.tsx:31-102` | contenteditable DOM ≠ 文本 |
| 粘贴用 `document.execCommand('insertText')` | `FormulaWorkbench.tsx:247` | 已废弃 API / 浏览器兼容 |

**Guardrail**：
- 同一份“已选字段”只保留一个 source of truth（现在是 token DOM + `onFieldsChange`）。
- `serializeNode` / `tokenFor` / chip 构造抽纯函数 + 单测。
- 粘贴改成 Range + text node，不依赖 `execCommand`。

## 5. 测试：能跑 ≠ 会断言

| 现象 | 证据 | 风险 |
|---|---|---|
| UI 脚本只 `console.log`，不 assert 公式是否正确 | `web/tests/smoke.mjs`、`formula.mjs` | 出现错误公式仍“通过” |
| 测试依赖真实 Feishu / 真实 Claude CLI | 同上 | 慢、贵、偶发超时 |
| 第一次 `test:formula` 120s 超时 | 对话；后来改为等待 `.formula-box, .error` + 180s | 失败原因不可见 |
| 没有 parser/validator/序列化单测 | 当前测试目录 | 边界 bug 无回归保护 |

**Guardrail**：确定性单测（parser fixture、validator、serializeNode）+ mock 掉 Claude 的 API 测试 + 少量真实 smoke。真实 smoke 只做集成验收，不做唯一正确性来源。

## 6. 性能：这次实测没崩，但要设预算

原型（真实服务 + Playwright，`scripts/dev/prototypes/`）：

| 数据规模 | 加载到 `.recipe-row` | DOM 节点 | 配方行 | 页面高度 | JS heap |
|---|---|---|---|---|---|
| 5 sheet × 40 列（200 列） | 354ms | 3,295 | 150 | 8,766px | 5.1MB |
| 10 sheet × 60 列（600 列） | 428ms | 10,120 | 500 | 26,450px | 8.6MB |

`build_prompt` 长度：40 列 1,072 字符；60 列 1,352 字符。当前 12 列完全不是问题；但：
- 没有列/行上限，`RecipeLineage` 一次渲染全部行；页面会变得极长。
- `syncEditor` 每次输入都遍历整个编辑器 DOM。
- 静态报告内联 3.5MB Mermaid。
- 没有性能预算测试。

**状态：已加性能预算测试**（`web/tests/perf-budget.mjs`，Batch 3）。

**Guardrail**：给 600/1000/2000 列设预算；超过阈值时提示/折叠/分页；`syncEditor` 可 debounce；报告 vendor 只在需要时加载。

## 7. 安全：已确认的 XSS，不是理论

原型 `scripts/dev/prototypes/make_xss_fixture.py` 把字段名改成：

```html
</div><script>document.title="XSS-EXECUTED"</script>
```

结果：
- `render_report.py --no-static` 生成的 HTML 里，Mermaid 标签含原始 `<script>`；用 Edge 打开后 `title: XSS-EXECUTED`。
- 默认静态渲染（Edge `--dump-dom`）在生成阶段就执行了脚本，最终 HTML 的 `title` 也是 `XSS-EXECUTED`。
- 根因：`render_report.py:118` `mlabel()` 只替换 `&`/引号/括号，不转义 `<`/`>`；`report_template.html` 用 `securityLevel: "loose"`。

**修复状态：Batch 1 已完成**（`mlabel` 转义 + `securityLevel: "strict"` + XSS 回归测试）。

**Guardrail（P0）**：
1. `mlabel` 转义 `<`/`>`（建议全角 `＜`/`＞` 或 HTML entity），并保留我们自己追加的 `<br/>`。
2. Mermaid `securityLevel: "strict"`。
3. 生成报告视为处理不可信输入；禁止在预渲染阶段执行表格内容。
4. 加 XSS 回归 fixture。

提示词侧：sheet 名/字段名/意图都会进 Claude prompt；本地工具也有 prompt injection 风险。建议给表格内容加明确分隔/角色说明，不把字段名当指令。

## 8. 流程与代码质量

- 直到清理阶段才 `git init`；之前无基线，删改风险高。
- `work/` 堆了 40+ 过程产物；`LineageGraph.tsx` 死代码留了很久；README 多次滞后。
- `App/FieldPalette/RecipeLineage` 三处重复 sheet 排序；兼容逻辑散落。
- 清理后：CSS 32.7KB → 14KB，删 24 个包；但 Phase 3 兼容重构还没做。

**Guardrail**：功能分支 + 小提交；每轮改完 build + smoke；死代码当轮删；文档和代码一起改；兼容代码集中并写测试。

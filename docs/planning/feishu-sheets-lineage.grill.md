# Grill Session: feishu-sheets-lineage

> 历史决策记录（2026-12-10）。文中旧脚本名 `fetch_workbook.py` / `analyze_lineage.py` 已由 `feishu_lineage` 包取代。

Started: 2026-12-10
Last updated: 2026-12-10
Status: complete
Domain: 飞书在线电子表格的数据血缘分析工具（Claude Code 技能 MVP）

## Summary

目标：给一个飞书电子表格链接，默认读取所有 sheet（可指定），识别字段、列角色（MVP 只分源数据/公式/混合/空列，不做主键），解析公式引用关系，输出列级血缘图 + 大白话解释。已决定先做 Claude Code 技能 MVP，测试文档已提供。

## Viability Probe

- **Worth doing**: 值得做，但 scope 改为“分析层 + 技能封装”。读取层用官方 lark-cli + lark-sheets skill；飞书自带 Ctrl+[ / 显示公式只覆盖格子级，无工作簿级列级血缘图与大白话解释。
- **Holds up**: 公式文本可通过 API 获取；列级图可行。风险：主键只能推断（用户倾向不做）；表头识别需规则；INDIRECT/OFFSET/数组公式无法静态解析；IMPORTRANGE 可跨文件（MVP 不递归）；大表需限制。
- **Already exists**: lark-cli 最新 1.0.100 + 官方 lark-sheets skill 提供 +workbook-info / +cells-get / +table-get；飞书自带引用查找；开源 Excel 血缘工具 linexcel、sheetgraph、SheetSentry、graphedexcel（不支持飞书在线表格/列级业务定性/中文解释）。
- **Better version**: 先做 Claude Code 技能 MVP：官方 CLI 取数 + 确定性 Python 分析 + Claude 生成解释与 HTML 报告；验证后再考虑插件封装/飞书文档/IMPORTRANGE 递归。
- **Verdict**: proceed with changed scope

## Decision Log

### DECIDED: 产品形态
- **Decision**: 先做 Claude Code 技能形态的 MVP，不做飞书开放平台应用。
- **Rationale**: 读取层已有官方工具，价值在分析层；技能形态最快验证。
- **Date**: 2026-12-10

### DECIDED: 源数据列定义
- **Decision**: 非公式、人工录入的列。
- **Date**: 2026-12-10

### DECIDED: 血缘粒度
- **Decision**: 列级为主；同列不同公式按主要模式 + 例外聚合。
- **Date**: 2026-12-10

### DECIDED: 测试文档
- **Decision**: https://example.feishu.cn/sheets/DEMO_TOKEN
- **Date**: 2026-12-10

### DECIDED: 主键列
- **Decision**: MVP 不做主键列；后续版本再议。
- **Rationale**: 主键只能推断；用户确认 MVP 先聚焦源数据列、公式列和引用关系。
- **Date**: 2026-12-10

### DECIDED: 数据访问
- **Decision**: 用 user 身份重新登录（`lark-cli auth login`），不依赖 bot scope。
- **Rationale**: user token 已过期；bot 缺 sheets 读权限。user 身份已有 sheets 读取 scope。
- **Date**: 2026-12-10

### DECIDED: 输出形态
- **Decision**: 默认在对话内输出列角色表 + 列级血缘图（Mermaid/PNG）+ 大白话，**每次同时导出 HTML**（默认 `work/report.html`）。空表不生成报告。
- **Rationale**: 用户要求“每次输出时还是得导出 HTML”；HTML 是固定交付物，对话内图表是主阅读面。
- **Date**: 2026-12-10（同日两次修正）

### DECIDED: IMPORTRANGE 范围
- **Decision**: MVP 不递归读取源文件；只画外部边并标 URL。
- **Rationale**: 跨文件递归会引入权限、嵌套层级和性能问题；先验证单文件血缘。
- **Date**: 2026-12-10

## Build Handoff

- 形态：项目内 Claude Code 技能（`.claude/skills/feishu-lineage/`）。
- 流程：`fetch_workbook.py`（调用 lark-cli 取 info + 值 + 公式）→ `analyze_lineage.py`（表头、列角色、公式模式、列级依赖图）→ Claude 写 `explanations.json` → `render_report.py`（HTML 报告）。
- 验收：测试文档能列出所有 sheet、每列角色、列级依赖图、每个公式模式的大白话解释，不崩。
- 主键、IMPORTRANGE 递归、飞书文档输出、正式 plugin 封装：后续版本。

## Build Progress（2026-12-10）

- user 身份登录成功（user: 用户683165，token 有效至 2026-12-10 23:19）。
- 技能已搭好：`.claude/skills/feishu-lineage/`（fetch / analyze / render + 模板 + SKILL.md）。
- 合成样本端到端跑通：`work/sample_analysis.json`、`work/sample_report.html`、`work/sample_report.png`。
- 测试表「测试」能读到，但**是空的**：1 个 `Sheet1`，200×20，revision 0。
- 空表端到端也跑通：`work/fetched.json` → `work/analysis.json` → `work/report.html`。
- 已往测试表写入真实结构数据：`订单`（6×7）+ `汇总`（4×5），含 `=C2*D2`、`=SUMIF('订单'!...)`、`INDIRECT`。
- 真实链路已验证：fetch 能区分公式与计算值；analyze 得到源数据 5 / 公式 6 / 混合 1，跨 sheet 9 条引用。
- 输出形态已修正：默认对话内图表 + 文字，HTML 仅可选导出；空表不再生成报告。

## Open Threads

- 无。表头规则待真实表格验证：默认“字段名所在行”，首行优先；若检测失败，报告里提示人工指定 `--header-row`。

## Parking Lot

- 是否封装成正式 Claude Code plugin / 飞书文档输出 / 飞书消息推送
- 大表性能与 API 限流策略
- 主键置信度算法（若保留）

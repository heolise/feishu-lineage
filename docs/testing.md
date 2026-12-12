# 测试手册

## 1. 前置

- Python 3.12
- Node 22（仅前端构建/测试）
- `lark-cli` 已安装且 user 身份可读目标表格
- `feishu-lineage` 已安装（`pip install -e .` 或 wheel）
- FastAPI / uvicorn（随包依赖）
- Edge 或 Chrome（UI 测试）
- 一个 MCP agent（可选；自动化测试用 HTTP 模拟）

```bash
lark-cli auth status
lark-cli auth login --domain sheets   # 如果 user 不是 ready
```

## 2. 启动

```bash
feishu-lineage ui              # 随包 Web UI，http://127.0.0.1:8000
```

测试/演示时可以用现有 analysis：

```bash
FEISHU_LINEAGE_HOME=work/plugin-home \
FEISHU_LINEAGE_ANALYSIS=work/analysis.json \
feishu-lineage ui --no-open
```

开发模式（Vite 5173 + 后端 8000）：

```bash
python start_web.py --dev
```

后端单独启动：

```bash
python -m uvicorn feishu_lineage.web_api:app --host 127.0.0.1 --port 8000
```

## 3. 造测试表

脚本：`scripts/dev/seed_test_sheet.py`。需要目标表格的 token 和两个 sheet id：

```bash
python -I scripts/dev/seed_test_sheet.py \
  --spreadsheet-token <TOKEN> \
  --orders-sheet-id <ORDERS_SHEET_ID> \
  --summary-sheet-id <SUMMARY_SHEET_ID>
```

它会在指定的飞书测试表里写入：

- `订单`：6 行 × 7 列；含 `=C2*D2`、`=C2+E2`、`=IF(...)`
- `汇总`：4 行 × 5 列；含 `COUNTIF`、`SUMIF`、`INDIRECT`

注意：**写公式必须用 `{"type":"formula","text":"=..."}`**，否则会变成文本。详见 [feishu-api-notes.md](feishu-api-notes.md)。

## 4. UI 冒烟测试

测试脚本在 `web/tests/`，使用 `playwright-core` + 本机 Edge，直接点真实页面。公式用例通过 request bridge 模拟 agent 回写，不调用 LLM。

### 4.1 字段 token 插入

```bash
cd web
npm run test:insert
```

验证：

- 点 `订单!C 金额`、`订单!D 税率` → 输入框出现 `[订单!C 金额] [订单!D 税率]`
- 光标移到最前面，点 `订单!E 税额` → token 插到最前面
- 点 token 的 × → token 数量减少，左侧按钮取消选中

### 4.2 获取可选 sheet

```bash
cd web
npm run test:sheets
```

验证：

- 输入 URL → 点“获取可选 sheet” → 出现 sheet 选项，默认全选
- 取消一个 → 选中数量减少
- 点“分析表格” → 请求体只带选中的 sheet；清空则按全部处理

### 4.3 目标 sheet / 目标列

```bash
cd web
npm run test:target
```

验证：

- 目标 sheet 只列已分析的 sheet
- 目标列可以输入已有列（如 `A`）或新列字母（如 `Z`）
- 选源数据列 `A` → 出现“会覆盖人工录入列”
- 输入新列 `Z` → 提示消失，`CURRENT TARGET` 显示 `汇总!Z`
- 提交请求的 `target.column = Z`，prompt 标记“新列”

### 4.4 公式生成（跨 sheet）

```bash
cd web
npm run test:formula
```

验证：

- 点 `订单!B 客户`、`订单!F 含税金额`
- 目标 sheet `汇总`，目标列 `C`
- 意图：按当前行的客户，汇总订单表里这个客户的含税金额
- 期望公式：`=SUMIF('订单'!B:B,A2,'订单'!F:F)`

> 这个用例会创建 UI 请求，再通过 `/api/formula/requests/{id}/submit` 模拟 agent 回写；不需要 Claude/API key。

### 4.5 手工验证新规则

在页面上点 `订单!C 金额`、`订单!D 税率`，目标选 `订单!G`，输入：

```text
按金额乘以 (1+税率) 算含税金额，超过 1500 标记大额，否则普通
```

已验证输出：

```text
=IF(C2*(1+D2)>1500,"大额","普通")
```

### 4.6 完整 smoke

```bash
cd web
npm run test:smoke
```

输出公式、解释、配方高亮数量，并写 `work/test-artifacts/smoke-result.png`。

### 4.7 边界与性能原型

原型脚本在 `scripts/dev/prototypes/`，输出在 `work/prototypes/`（已 gitignore）。

```bash
# 公式解析边界
python -I scripts/dev/prototypes/gen_parser_edge.py
python -I .claude/skills/feishu-lineage/scripts/analyze_lineage.py \
  --input work/prototypes/parser_edge_fetched.json \
  --out work/prototypes/parser_edge_analysis.json

# 生成公式 validator
python -I scripts/dev/prototypes/validate_formula.py

# 大数据性能：生成 200/600 列分析数据，起两个临时后端，再用 Playwright 量
python -I scripts/dev/prototypes/gen_large_analysis.py
LINEAGE_ANALYSIS=work/prototypes/large_analysis_5x40.json \
  python -m uvicorn server.app:app --port 8001
BASE_URL=http://127.0.0.1:8001 \
  node scripts/dev/prototypes/perf-large.mjs

# XSS fixture（故意生成恶意报告，别在正常浏览器里打开）
python -I scripts/dev/prototypes/make_xss_fixture.py
```

原型结论见 [reviews/ai-failure-patterns.md](reviews/ai-failure-patterns.md)。

### 4.8 回归测试与性能预算

```bash
# 前端纯函数单测（Vitest + jsdom）
cd web && npm run test:unit

# Python 回归：XSS、公式 validator、parser 边界
python -m unittest discover -s tests -v

# 性能预算（默认 8000；大数据用 8001/8002）
cd web && npm run test:perf
```

大数据性能预算示例：

```bash
python -I scripts/dev/prototypes/gen_large_analysis.py
FEISHU_LINEAGE_HOME=work/plugin-home \
FEISHU_LINEAGE_ANALYSIS=work/prototypes/large_analysis_10x60.json \
  python -m uvicorn feishu_lineage.web_api:app --port 8002
cd web
BASE_URL=http://127.0.0.1:8002 npm run test:perf
```

预算：加载 < 2.5s、DOM < 30k、heap < 100MB、页面高度 < 40,000px（600 列实测 428ms / 10,120 DOM / 8.6MB / 26,450px）。

## 5. API 测试

```bash
curl -s http://127.0.0.1:8000/api/health
curl -s http://127.0.0.1:8000/api/analysis | head -c 500
```

获取可选 sheet：

```bash
curl -s -X POST http://127.0.0.1:8000/api/sheets \
  -H "Content-Type: application/json" \
  -d '{"url":"https://xxx.feishu.cn/sheets/TOKEN"}'
```

创建公式请求（UI 同款）：

```bash
curl -s -X POST http://127.0.0.1:8000/api/formula/requests \
  -H "Content-Type: application/json" \
  --data-binary @web/tests/fixtures/formula_req.json
```

模拟 agent 回写：

```bash
curl -s -X POST http://127.0.0.1:8000/api/formula/requests/<ID>/submit \
  -H "Content-Type: application/json" \
  -d "{\"formula\":\"=SUMIF('订单'!B:B,A2,'订单'!F:F)\",\"explanation\":\"按客户汇总\"}"
```

## 6. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| 页面加载失败 / 404 | 没有 analysis 数据 | `feishu-lineage analyze --url ...`，或 UI 顶部粘贴链接分析 |
| 点“提交给 Agent”一直等待 | 没有 MCP agent 连接 | `feishu-lineage requests --status pending`，然后 `feishu-lineage submit ...`，或配置 MCP client |
| 读表权限错误 | user token 过期 | `lark-cli auth login --domain sheets`；`feishu-lineage doctor` |
| 端口占用 | 8000/5173 已有进程 | 换端口或结束旧进程 |
| UI 静态资源 404 | wheel 里没带 web 资源 | 重新构建 wheel；确认 `feishu_lineage/web/index.html` 存在 |
| 测试脚本 0 个高亮 | 页面结构变了 | 更新选择器；当前使用 `.recipe-chip.selected` / `.recipe-target.selected` |

## 7. 截图

最终截图放在 `docs/screenshots/`：

- `web-legend-bar.png`：当前主界面
- `formula-generation.png`：公式生成结果
- `token-editor.png`：输入框里的彩色字段 token 与 ×

过程截图不要放进仓库根目录，统一由 `work/` 承载并在 `.gitignore` 中忽略。

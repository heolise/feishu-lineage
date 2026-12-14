# 测试手册

## 1. 自动化测试

自动化测试不依赖 `lark-cli`、飞书账号或浏览器（外部调用均被 mock）。

### Python

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
```

覆盖：公式校验、请求队列、附件预算、批量共享上下文、写回安全/回滚、预览与新鲜度、解析器边界。

### 前端

```bash
cd web
npm ci
npm run typecheck
npm run test:unit
npm run build
```

### 本地开发模式

- `feishu-lineage ui --no-open --port 8000`：FastAPI 服务，同时挂载随包静态 UI（`feishu_lineage/web`）；开发时仅使用其 API。
- `cd web && npm run dev`：Vite 开发服务器（http://127.0.0.1:5173），热更新 `web/src`，`/api` 代理到 8000。
- 开发时应打开 5173；8000 页面只在测试打包产物时使用。

CI 配置见 [.github/workflows/ci.yml](../.github/workflows/ci.yml)，与上述命令一致，并额外构建 wheel 检查随包 UI 资源。

## 2. 真实飞书环境手工验证

需要 `lark-cli` 已登录 user 身份（`lark-cli auth status`），以及一个**测试用**飞书电子表格（不要使用生产表）。

```bash
feishu-lineage doctor
feishu-lineage sheets --url "https://xxx.feishu.cn/sheets/TOKEN"
feishu-lineage analyze --url "https://xxx.feishu.cn/sheets/TOKEN"
feishu-lineage ui --no-open   # http://127.0.0.1:8000
```

建议按以下顺序检查：

1. **分析 / 预览**：UI 选择表格分析；确认 sheet 列表、列角色、血缘配方、预览（标题/副标题/表头/数据/合计/备注）与行数上限。
2. **MCP 接入**：配置任意 MCP 客户端运行 `feishu-lineage mcp`；在 UI 提交单个请求，依次调用 `list_pending_formula_requests` → `get_formula_request` → `submit_formula`，确认 UI 显示公式/规则总结/试算。
3. **多目标批量**：UI 添加 2 个目标并提交；`list_pending_formula_requests` 应共享 `context_id`；用 `get_formula_batch(context_id)` 一次取共享 prompt + 各目标差异，再分别提交。
4. **附件**：上传大文本文件（>8000 字）确认 UI 显示「已截断」，prompt 中 `text_total_chars` / `text_truncated` / `path` 正确，单文件 ≤8000、合计 ≤16000。
5. **写回**：只对**新的空列**测试。检查源数据/公式/混合列均被拒绝；为新列创建表头、输入起止行、输入确认文本 `sheet!列` 后写入；确认回读、CSV/XLSX 备份、写入历史、审计、撤销均正常，并确认撤销后单元格恢复为空。
6. **新鲜度**：修改测试表表头（或新增列）后点「检查更新」，确认提示结构变化；恢复后检查通过。

## 3. 常见问题

| 现象 | 原因 | 处理 |
|---|---|---|
| MCP `analyze_spreadsheet` 卡住 | 子进程继承了 MCP stdio stdin（旧版本） | 升级到含 `stdin=DEVNULL` 修复的版本 |
| 页面加载失败 / 404 | 还没有 analysis 数据 | 在 UI 顶部粘贴链接分析，或运行 `feishu-lineage analyze` |
| 点“提交给 Agent”一直等待 | 没有 MCP agent 连接 | 配置 MCP 客户端，或用 `feishu-lineage requests` / `submit` |
| 读表权限错误 | `lark-cli` user token 过期 | `lark-cli auth login --domain sheets` |
| 写回被拒绝 | 目标列是源数据/公式/混合列 | 选择新列或空列（如 `H`、`Z`） |
| 端口占用 | 8000/5173 已有进程 | 换端口 `feishu-lineage ui --port 8010` |
| UI 静态资源 404 | wheel 未包含 `feishu_lineage/web` | 重新构建 wheel，确认包内存在 `web/index.html` 与 `web/assets` |

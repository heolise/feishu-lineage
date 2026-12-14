# 插件使用：任意 agent + 随包 Web UI

`feishu-lineage` 是一个独立的 Python 包，**不绑定 Claude Code**：

- **CLI**：任何能执行命令的 agent 都能用。
- **MCP server**：任何 MCP 客户端都能用（Claude Code、Cursor、其他）。
- **Web UI**：随包分发，用户可以在输入框里写提示词。
- **公式由调用方 agent 生成**：插件自身不调用 LLM，不需要 API key。

## 1. 安装

从仓库源码安装（推荐）：

```bash
python -m pip install .
# 或开发模式（含测试依赖）
python -m pip install -e ".[dev]"
```

可选：先构建 wheel 再安装：

```bash
python -m pip wheel . --no-deps -w dist
python -m pip install dist/feishu_lineage-0.1.0-py3-none-any.whl
```

安装后有两个入口：

```bash
feishu-lineage --help
feishu-lineage-mcp      # MCP stdio server
```

## 2. 飞书认证

插件依赖本机 `lark-cli`：

```bash
lark-cli auth status
lark-cli auth login --domain sheets
feishu-lineage doctor
```

## 3. CLI

```bash
# 获取表格的可选 sheet 列表
feishu-lineage sheets --url "https://xxx.feishu.cn/sheets/TOKEN"

# 分析表格，写入 ~/.feishu-lineage/analysis.json
feishu-lineage analyze --url "https://xxx.feishu.cn/sheets/TOKEN"

# 启动随包 Web UI
feishu-lineage ui

# 输出某目标列的 schema/公式上下文（agent 可直接用）
feishu-lineage context --sheet 汇总 --column C --intent "按客户汇总含税金额"

# 校验公式
feishu-lineage validate --sheet 汇总 --formula "=SUMIF('订单'!B:B,A2,'订单'!F:F)"

# 查看 UI 创建的待处理请求
feishu-lineage requests --status pending

# 提交 agent 生成的公式（CLI fallback）
feishu-lineage submit --request-id <ID> --formula "=..."
```

## 4. Web UI + Agent 交接

UI 的“提交给 Agent”**不会调用 LLM**，而是：

0. 粘贴链接，点“获取可选 sheet”，勾选要分析的表；清空 = 全部。
1. 选目标 sheet + 目标列（目标列可输入新列字母，如 `H`；源数据列会提示当前版本不可写回）。
2. UI 把“目标 + 点选字段 + 提示词”写入 `~/.feishu-lineage/requests/<id>.json`，状态 `pending`。
3. 任意 MCP agent 调用：
   - `list_pending_formula_requests()` → 找到待处理请求（批量请求带同一 `context_id`）
   - 单个请求：`get_formula_request(id)` → 拿到精简 prompt（默认不含重复 context）
   - 多目标批量：`get_formula_batch(context_id)` → 一次拿共享 `shared_prompt` + 每个请求的 `target_prompt`，按 `shared_prompt + "\n\n" + target_prompt` 拼接
   - 用**自己的模型**生成公式
   - `submit_formula(id, formula, explanation, assumptions, warnings)` → 校验并回写
4. UI 每秒轮询同一个文件，显示公式/解释/警告。
5. 如果 agent 不是 MCP 客户端，可以用 `feishu-lineage requests` + `feishu-lineage submit`，或复制 UI 里的请求给 agent。

## 5. MCP 配置

通用 MCP 客户端配置（示例）：

```json
{
  "mcpServers": {
    "feishu-lineage": {
      "command": "feishu-lineage",
      "args": ["mcp"]
    }
  }
}
```

如果通过 `uvx` 运行：

```json
{
  "mcpServers": {
    "feishu-lineage": {
      "command": "uvx",
      "args": ["--from", "feishu-lineage", "feishu-lineage-mcp"]
    }
  }
}
```

> 这不是 Claude Code 专属配置；任何支持 MCP stdio 的客户端都可以用。

### MCP 工具

| 工具 | 作用 |
|---|---|
| `list_sheets` | 获取表格的可选 sheet（不读单元格） |
| `analyze_spreadsheet` | 分析飞书 URL，写入 analysis.json |
| `get_lineage` | 读取列级血缘 |
| `get_column_context` | 某目标列的 schema/公式上下文 |
| `list_pending_formula_requests` | UI 里待处理的公式请求 |
| `get_formula_request` | 读取请求（默认只返回精简 prompt；`include_context=True` 才带结构化 context） |
| `get_formula_batch` | 读取批量请求：共享 `shared_prompt` 只返回一次 + 各目标 `target_prompt` |
| `submit_formula` | 回写公式，自动校验 |
| `validate_formula` | 提交前校验 |

## 6. 附件预算

- 每个文档提取文本上限 20000 字；发送给 agent 时按**单文件 8000 字、总计 16000 字**预算截断。
- 每个附件都带 `text_total_chars`、`text_truncated` 和本地 `path`；被截断时 prompt 会提示 agent 需要时读取本地全文。
- UI 在附件 chip 和预览面板显示「已截断」。

## 7. 数据与安全

- 默认数据目录：`~/.feishu-lineage/`
  - `analysis.json`、`fetched.json`、`requests/`
- 可覆盖：
  - `FEISHU_LINEAGE_HOME`
  - `FEISHU_LINEAGE_ANALYSIS`
- UI/API 只监听 `127.0.0.1`，没有登录/多租户；不要暴露公网。
- 插件不持有 LLM API key；公式由调用方 agent 生成。
- 飞书数据经 `lark-cli` 读取；写回必须经过 UI 预览、用户确认，只写目标范围。

## 8. 分发前 TODO

- 发布到 PyPI（当前 wheel 已可本地安装）。
- 选择 LICENSE（MIT/Apache-2.0 等）。
- 加 CI：Python 单测 + wheel 构建 + UI 构建。
- 为不同 MCP 客户端补充配置示例。
- 如需普通飞书用户“零安装”，再评估飞书 OAuth / 妙搭 / 托管服务。

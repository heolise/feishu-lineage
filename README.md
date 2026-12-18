# 飞书表格数据血缘插件

独立 Python 包：

- **CLI**：任何能执行命令的 agent 都能用
- **MCP server**：任何 MCP 客户端都能用
- **Web UI**：随包分发，用户在输入框里写提示词、点字段
- **公式由调用方 agent 生成**：插件不调用 LLM，不需要 API key

功能：读取飞书在线电子表格（默认所有 sheet），输出列级血缘、源数据/公式/混合列、跨 sheet 引用，并用“输入字段 → 目标列”的配方流水线展示；UI 的公式请求交给已连接的 agent 生成。支持多目标列、图片/文档附件、写入预览与用户确认后的飞书写回。

## 安装

需要 Python 3.10+，以及已登录 user 身份的 `lark-cli`。

```bash
# 从仓库安装（推荐）
python -m pip install .
# 或开发模式（含测试依赖）
python -m pip install -e ".[dev]"

# 可选：先构建 wheel 再安装
python -m pip wheel . --no-deps -w dist
python -m pip install dist/feishu_lineage-0.1.0-py3-none-any.whl
```

```bash
feishu-lineage --help
```

## 快速开始

```bash
# 1. 飞书授权（user 身份）
lark-cli auth status
lark-cli auth login --domain sheets
feishu-lineage doctor

# 2. 可选：先看有哪些 sheet
feishu-lineage sheets --url "https://xxx.feishu.cn/sheets/TOKEN"

# 3. 分析表格（写入 ~/.feishu-lineage/analysis.json）
feishu-lineage analyze --url "https://xxx.feishu.cn/sheets/TOKEN"

# 4. 启动 Web UI（单进程、单端口，同时提供页面与 /api）
feishu-lineage ui
# http://127.0.0.1:8000
```

正式运行只需要这一个命令、一个端口（默认 8000），不需要 Node、Vite 或 5173：打包后的前端已随 wheel 分发，由同一个 FastAPI 进程提供静态页面和 `/api`。

MCP 客户端配置（通用）：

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

## 使用流程

![飞书血缘工作台使用流程：粘贴链接并分析、查看列级血缘、选目标并写需求、提交给 Agent 查看公式、按需预览并确认写回](docs/assets/user-flow.png)

1. 用户在 Web UI 粘贴链接 → “获取可选 sheet” → 勾选要分析的表（清空 = 全部）→ 分析。
2. 选目标 sheet + 目标列（可输入新列字母）、点字段、写提示词。
3. 点“提交给 Agent”：UI 把请求写入 `~/.feishu-lineage/requests/<id>.json`。
4. 任意 MCP agent：
   - `list_pending_formula_requests`
   - `get_formula_request`
   - 用自己的模型生成公式
   - `submit_formula`
5. UI 轮询并显示公式、规则总结、假设、警告。
6. 需要写回时：点“写入飞书” → 检查表头/新列表头 → 输入起止行 → 预览旧/新公式 → 勾选并输入确认文本 → 只写目标范围 → 回读校验。

分析超过 6 小时时，页面顶部会提示可能过期；点“检查更新”只读取 sheet 列表和表头，发现新增/改名/删除列会提示重新分析。

附件：图片和文档会保存到本地并随请求传入 agent；文档会尽量提取文本，界面显示将发送字数并可展开预览前 2000 字。发送给 agent 的文本按单文件 8000 字、总计 16000 字预算截断，并附带原始字数、`text_truncated` 和本地 `path`；飞书链接当前以 URL 传入，不自动抓取链接正文。

没有 MCP 的 agent 可以用 CLI fallback：

```bash
feishu-lineage requests --status pending
feishu-lineage submit --request-id <ID> --formula "=..."
```

## 目录

```text
feishu_lineage/                 # 插件包
  cli.py                        # CLI 入口
  mcp_server.py                 # MCP stdio server
  web_api.py                    # 随包 Web UI + API
  context.py                    # 交给 agent 的 schema/prompt
  bridge.py                     # UI ↔ agent 请求队列
  validate.py                   # 公式/请求校验
  write.py                      # 安全写回：计划/token/备份/撤销
  fetch.py / analyze.py         # 飞书取数 + 血缘分析
  proc.py / lookup.py           # 子进程适配 / 公共查找工具
  web/                          # 构建后的前端（随 wheel 分发）
web/                            # 前端源码（React + Vite）
tests/                          # Python 回归测试
docs/                           # 插件、架构、API、测试文档
dist/                           # wheel 构建产物（gitignore）
```

## 文档

- [插件使用（任意 agent）](docs/plugin.md)
- [架构说明](docs/architecture.md)
- [飞书 API 笔记](docs/feishu-api-notes.md)
- [测试手册](docs/testing.md)

## 限制

- 依赖 `lark-cli` 已登录 user 身份；普通飞书用户“零安装”需要后续做 OAuth/妙搭/托管。
- 插件不调用 LLM；必须有一个 MCP/CLI agent 来生成公式。
- 写回只允许新列/空列；源数据、公式、混合列均禁止；必须预览并由用户输入确认文本。
- 新建列写回会在目标表头行创建表头。
- 写接口只接受本地工作台 Origin，并绑定完整计划 token；MCP 不暴露写入工具。
- 列级血缘，静态配方视图；`INDIRECT/OFFSET` 无法静态追踪；`IMPORTRANGE` 不递归。
- 本地工具，无登录/多租户；本地 API 没有鉴权，不要暴露公网。

## 开发

```bash
python -m pip install -e ".[dev]"
python -m pytest -q
cd web && npm ci && npm run build && npm run test:unit
```

本地开发模式（仅开发时需要 5173，不参与正式运行）：

- `feishu-lineage ui --no-open --port 8000` 启动 FastAPI；它同时挂载随包静态 UI（`feishu_lineage/web`），开发时只把它当 API 服务用。
- 另开终端执行 `cd web && npm run dev`，访问 [http://127.0.0.1:5173](http://127.0.0.1:5173)；Vite 直接服务 `web/src` 源码（热更新），并把 `/api` 代理到 8000。
- 正式运行时不需要启动 Vite，也不需要 5173；只运行 `feishu-lineage ui`，浏览器开 8000 即可。

## 许可证

[MIT](LICENSE)

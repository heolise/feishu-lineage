# 仓库清理方案

扫描日期：2026-12-14
范围：`仓库根目录`（91 个 tracked 文件；不含 `web/node_modules`、`web/dist`、`work/` 运行产物）
基线：Python 72 passed；`npm run build` 原本只跑 Vite、不检查类型；`npx tsc --noEmit` 曾有 5 个错误。

## 0. 结论

仓库里没有成块的注释代码（0 处）。主要问题是三层历史复制和散落的兼容兜底：

1. **死代码 / 旧原型**：`server/`（直接调 Claude CLI 的旧架构）、一次性 prototype、前端未使用 API/导出/CSS。**直接删除**。
2. **重复实现**：`.claude` skill 内的 `fetch_workbook.py`（与包字节相同）、`analyze_lineage.py`（已过期副本）。**统一到 `feishu_lineage` 包后再删**。
3. **兼容补丁**：Windows `.cmd` 解析 3 份、lark-cli 输出多路猜测、`pipeline` 用子进程绕开重构、`locals().get(...)` 兜底。**先重构再删除**；真实平台适配保留并加注释。

原则：**删掉的代码不要再注释保留**，历史交给 git；兼容分支集中到一处并配测试。

---

## 1. 直接删除（P0）

| # | 位置 | 状态 | 处理 |
|---|---|---|---|
| A1 | `server/`（`app.py` / `formula.py` / `formula_validate.py` / `__init__.py`，477 行） | 已删除 | 无 import、不进 wheel，且旧 validator 会拒绝新列；相关文档已改到 `feishu_lineage` |
| A2 | `.claude/skills/feishu-lineage/scripts/fetch_workbook.py` | 已删除 | 与 `feishu_lineage/fetch.py` 字节相同；SKILL.md 改走 `python -I -m feishu_lineage.fetch` |
| A3 | `.claude/skills/feishu-lineage/examples/sample_fetched.json` | 已删除 | 0 引用 |
| A4 | `scripts/dev/prototypes/validate_formula.py` | 已删除 | 已被 `feishu_lineage/validate.py` + `tests/test_formula_validate.py` 取代 |
| A5 | `scripts/dev/prototypes/make_xss_fixture.py` | 已删除 | XSS 回归已在 `tests/test_render_report.py` 内联构造 |
| A6 | `backupWrite()` + `POST /api/write/backup` + `WriteBackupRequest` / `WriteBackup` 类型 | 已删除 | UI 只用 `GET /api/write/backup/{id}`；`write.get_backup()` 保留给测试 |
| A7 | `GET /api/formula/requests` | 已删除 | 无 UI/MCP/文档消费者；删除可减少无 Origin 保护的读接口 |
| A8 | 前端小死件 | 已删除 | `FormulaRequest` 未使用 import；`role === 'new'` 死分支；`isNew` 字段；`LookupEntry.sheet/color` 及 `colorIndexOf`；`expectedConfirmation` 重复；`SHEET_COLORS` 取消 export；`.actions` / `.result` / `.composer-copy` / `.data-source-sheets` CSS |
| A9 | Python 小死件 | 已删除 | `cli.py` 的 `import os`；`preview.py` 的 `Path`；`uploads.DOC_EXTENSIONS`；`fetch.py` / `analyze.py` 顶部过期 docstring |

## 2. 通过重构消除的兼容/重复代码（P1/P2）

| # | 位置 | 问题 | 重构方案 | 验证 |
|---|---|---|---|---|
| B1 | `fetch.py:38-43`、`seed_test_sheet.py:29-45`、`start_web.py:30-34`、`cli.py:134-149` | `.cmd` 解析 3 份 + `shell=True` 绕过 | 新建 `feishu_lineage/proc.py` 统一 `resolve_command(name)`；优先真实 `.exe`、其次 `which`、最后 `cmd /c`；全部调用它 | Windows 上 `doctor`、取数、写回 |
| B2 | `pipeline.py:14-24` | `_run_module` 用子进程跑同包模块，只为绕开 argparse | 拆出 `fetch_workbook()` / `analyze_fetched()`，`analyze_url` 直接调用，删 `_run_module` | `pytest` + 真实分析 |
| B3 | `fetch.py:70-78,123-172` | `deep_find` + snake/camel 多形状兜底，均为未测试猜测 | 固定 lark-cli 支持版本；把真实 `+info`/`+read` 响应存 fixture；严格解析，失败报明确错误 | 新 fixture 测试 |
| B4 | `.claude/skills/.../analyze_lineage.py` | 与 `feishu_lineage/analyze.py` 已分叉；`test_parser_edge.py` 测的是副本 | 测试先改 import 到 `feishu_lineage.analyze`；更新 SKILL/docs 后删除副本 | `pytest tests/test_parser_edge.py` |
| B5 | `write.py:501` | `locals().get("mismatches", [])` 兜底 | 在 `try` 前初始化 `mismatches`，直接引用 | `tests/test_write.py` |
| B6 | `uploads.py:79` | 提取失败 `except Exception: return ""`，伪装成“无文本” | 返回 `text_error`，UI 显示解析失败原因 | 上传损坏文件用例 |
| B7 | `start_web.py:47-61` | 生产分支重复 `feishu-lineage ui`，启动时改写 tracked 的 `feishu_lineage/web` | 只保留 `--dev`；构建/同步移到独立脚本；生产用 `feishu-lineage ui` | `--dev` + `feishu-lineage ui` |
| B8 | `context.py` / `write.py` / `preview.py` / `cli.py` / `mcp_server.py` / `freshness.py` | sheet/列查找、列字母转换各 4–5 份 | 抽公共 `find_sheet` / `find_column` / 字母转换（约定 0/1-based） | 全量 pytest |
| B9 | 前端 4 处 sheet 排序、2 处 `hasCross`、约 18 处 `sheet!column` | 逻辑重复 | 新增 `web/src/lineage.ts`：`orderSheets` / `hasCross` / `fieldKey` | `tsc` + UI smoke |
| B10 | `web/tsconfig.json`、`web/package.json` | build 不跑类型检查 | **已完成**：先修 `WritePanel` 的 `plan` 空值与死分支；添加 `typecheck` 脚本并让 `build` 先跑 `tsc --noEmit` | `npm run build` |
| B11 | `FormulaWorkbench.tsx`、`types.ts` | `FormulaTarget` ≈ `FieldRef`、`RuleAttachment` ≈ `FormulaAttachment`、write target 形状重复 | 复用/扩展已有类型；内部类型取消 export | `tsc` |
| B12 | `web/src/api.ts` | 16 个 wrapper 重复 fetch/错误处理 | 抽 `requestJson()` | `tsc` + unit |
| B13 | `.claude/skills/.../render_report.py` | 唯一的 HTML 导出实现不在包内 | 可选：迁移到 `feishu_lineage/report.py` + `feishu-lineage report`，再删 skill 副本 | 报告 XSS 测试 |

## 3. 保留 + 加注释（真实适配，不要删）

| 位置 | 原因 | 注释要点 |
|---|---|---|
| B1 统一后的 `resolve_command` | Windows 上 `lark-cli` / `npm` 是 `.cmd` | 平台适配，优先 `.exe` 避免 cmd 改写 JSON |
| `combine_grids` / Formula+Value 双读 | lark-cli 没有一次返回 value+formula 的接口 | API 限制，不是兼容补丁 |
| `render_report.py` 的 Edge/Chrome 查找 + `templates/vendor/mermaid.min.js` | 离线 HTML 报告功能 | 版本/来源/许可证；预渲染是功能 |
| `start_web.py --dev` | Vite 5173 + 后端 8000 开发流 | 仅开发；生产用 `feishu-lineage ui` |
| `ALLOWED_UI_ORIGINS` / localhost CORS | 写接口安全边界 | 仅本机 UI，不要为公网放开 |
| MCP tools / FastAPI routes | 装饰器/路由动态注册，grep 看似无引用 | 不要按文本引用数删除 |
| `work/analysis.json` 与 `tests/fixtures/analysis.json` | 前者是可变动 demo，后者是稳定 fixture | 故意两份 |
| `start_web.py` 的 `import feishu_lineage` | 安装探测 | 保留 `# noqa: F401` |
| `.claude/.../render_report.py` | B13 完成前是唯一 HTML 导出 | 保留 |
| `docs/reviews/`、`docs/planning/` | 历史复盘/决策 | 已加 historical 标注 |

## 4. 执行顺序

- **Phase 0：完成**
  - 修 `WritePanel` 的 `plan` 空值判断与 `FormulaWorkbench` 的 `role === 'new'` 死分支，`tsc --noEmit` 已通过。
  - `web/package.json` 增加 `typecheck`；`build` 现在先跑 `tsc --noEmit`。
- **Phase 1：完成**
  - 删除 A1–A5；同步更新 `README.md`、`docs/architecture.md`、`docs/testing.md`、`docs/feishu-api-notes.md`、`SKILL.md`。
  - `docs/reviews/`、`docs/planning/` 加 historical 标注。
- **Phase 2：完成** — A6–A9 前端/API/Python 死件 + 死 CSS；另修复 freshness 对 `analyze` 生成的空列占位名 `列X` 误报表头被删除。`tsc`（含 unused 检查）、unit、build、UI smoke 均通过。
- **Phase 3：待做** — B1–B4 兼容重构（B3 单独分支，先抓真实 fixture）；pytest + 真实取数/写回 smoke。
- **Phase 4：待做** — B5–B9；pytest + `npm run test:perf` + 写回历史验证。
- **Phase 5：可选** — B12/B13；`web/tests/*.mjs` 数据驱动化（当前依赖 `work/analysis.json` 的 `订单`/`汇总` demo 数据）。

## 5. 验收清单

```bash
# 死代码应归零（历史标注文档除外）
git grep -n "from server\|import server\|server\.app"
git grep -n "fetch_workbook\|analyze_lineage"
git grep -n "backupWrite\|DOC_EXTENSIONS\|locals().get(\"mismatches\""

# 基线
python -m pytest -q
cd web && npx tsc --noEmit && npm run build && npm run test:unit

# 模块入口
python -I -m feishu_lineage.fetch --help
python -I -m feishu_lineage.analyze --help
python -m pip wheel . --no-deps -w dist
python -m zipfile -l dist/feishu_lineage-0.1.0-py3-none-any.whl | rg "web/assets"
```

## 6. 不要做

1. 不要把删除的兼容代码改成注释；历史由 git 保存。
2. 不要在抓真实 lark-cli fixture 前删除 `deep_find` / 多形状解析。
3. 不要删 `combine_grids`（API 能力缺口，不是补丁）。
4. 不要按 grep 引用数删 MCP tool / FastAPI handler。
5. 不要整批删 `web/tests/*.mjs`；先改成数据驱动或明确依赖 demo analysis。
6. 不要在 B13 完成前删 `render_report.py`。

## 7. 历史

旧版清理方案（2026-12-11）已完成 Phase 1/2；其 Phase 3/4 条目已并入本文件 B1–B4、B13。`server/` 相关条目随旧原型删除而作废。

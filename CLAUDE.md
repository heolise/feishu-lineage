# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

`feishu-lineage` is a standalone Python package (CLI + MCP server + bundled React web UI) for Feishu/Lark spreadsheet lineage analysis and safe formula write-back. The plugin does **not** call an LLM; formula generation is delegated to whichever agent is connected through MCP or the CLI fallback.

## Commands

### Install & run

```bash
python -m pip install -e ".[dev]"     # editable install + pytest
cd web && npm ci                       # frontend dependencies

feishu-lineage ui                      # production: single process/port 8000 serves UI + /api
feishu-lineage mcp                     # MCP stdio server
feishu-lineage doctor                  # lark-cli auth check
```

Development requires two processes: run `feishu-lineage ui --no-open --port 8000` for the API, and `cd web && npm run dev` for Vite on 5173. Vite proxies `/api` to 8000; open 5173, not 8000. Production needs only `feishu-lineage ui`; Node/Vite/5173 are not used.

### Tests

```bash
python -m pytest -q                                   # all Python tests (mock lark-cli; no network/auth)
python -m pytest tests/test_write.py -q               # one file
python -m pytest tests/test_write.py -k shift -q      # one test/pattern

cd web
npm run typecheck                                     # tsc --noEmit (noUnusedLocals/Parameters enabled)
npm run test:unit                                     # vitest (web/src/*.test.ts)
npm run build                                         # typecheck + vite build -> web/dist
```

CI (`.github/workflows/ci.yml`) runs pytest, wheel build, and frontend build/unit tests.

### Packaging (important)

`feishu-lineage ui` serves the bundled static UI from `feishu_lineage/web/` (tracked in git), not from `web/dist/`. After modifying `web/src`:

```bash
cd web && npm run build
cd ..
rm -rf feishu_lineage/web/assets feishu_lineage/web/index.html
cp -r web/dist/. feishu_lineage/web/
rm -rf build feishu_lineage.egg-info
python -m pip wheel . --no-deps -w dist
```

Don't rebuild the wheel without clearing `build/` and `feishu_lineage.egg-info/`, or stale assets can be packaged.

## Architecture

### Data flow

1. `feishu_lineage/fetch.py` calls `lark-cli` (user identity) to read `+info` and formula/value grids, writing `fetched.json` under `FEISHU_LINEAGE_HOME` (default `~/.feishu-lineage`).
2. `feishu_lineage/analyze.py` detects the header row and classifies columns (`source` / `formula` / `mixed` / `empty`), normalizes formula patterns, extracts dependencies/cross-sheet edges, and writes `analysis.json` (`FEISHU_LINEAGE_ANALYSIS` overrides its path).
3. `feishu_lineage/pipeline.py` wires fetch → analyze directly in-process via `fetch.fetch_workbook()` and `analyze.analyze_fetched()` (no subprocess).
4. `feishu_lineage/web_api.py` serves the bundled UI and the `/api/*` endpoints; `feishu_lineage/mcp_server.py` exposes 9 MCP tools. Neither generates formulas.
5. `feishu_lineage/preview.py` reads the same `fetched.json` for row classification/preview; `freshness.py` compares analyzed headers with the live sheet (`+info` + header row only).

`proc.py` resolves `lark-cli` (on Windows prefers the npm package's `.exe`, otherwise `cmd.exe /c` for `.cmd` shims). **All subprocesses that may run under the MCP stdio server must use `stdin=subprocess.DEVNULL`**, or nested children inherit the MCP stdin pipe and hang. `lookup.py` holds shared sheet/column lookups and 1-based A1 column index conversion.

### Formula request bridge (UI ↔ agent)

- UI creates requests via `POST /api/formula/requests` (single) or `POST /api/formula/requests/batch` (multi-target).
- `context.py` builds compact prompts:
  - `build_context()` → `target`, `fields`, `intent`, `sheets`, `existing_patterns`, `attachments`, `analysis_path`, `prompt`.
  - `build_batch_context()` → one `shared_prompt` plus per-target `target_prompt`; `get_formula_batch(context_id)` returns the shared prompt once and the deltas.
  - Attachment text is budgeted at **8000 chars/file and 16000 chars total**, with `text_total_chars`, `text_truncated`, and local `path`; `intent` is capped at 4000 chars.
- Requests are JSON files in `~/.feishu-lineage/requests/<id>.json`; batch shared contexts in `~/.feishu-lineage/contexts/<context_id>.json`. Raw batch requests store only target deltas (`target_prompt`), never a duplicated `prompt`/`context`.
- `bridge.get_public_request()` reconstructs `prompt`; `get_formula_request` is lean by default (`include_context=True` for structured context). UI polls `GET /api/formula/requests/{id}` every second.
- MCP tools: `list_sheets`, `analyze_spreadsheet`, `get_lineage`, `get_column_context`, `list_pending_formula_requests`, `get_formula_request`, `get_formula_batch`, `submit_formula`, `validate_formula`. There is deliberately **no MCP write-back tool**.

### Write-back safety (web API only)

- `feishu_lineage/write.py` implements check → plan → apply → readback → rollback/undo/audit/backup.
- Write endpoints require the `Origin` header to be one of the local UI origins (`ALLOWED_UI_ORIGINS` in `web_api.py`).
- `check_target()` blocks `formula`, `source`, and `mixed` columns; only new/empty columns are writable. New columns may create a header at the header row.
- `build_plan()` computes a full-plan HMAC token (target, range, header, formula template, cells, expiry); plans live under `~/.feishu-lineage/write_plans/` with 24h TTL.
- `apply_plan()` requires `confirmed=true` and exact confirmation text `sheet!column`, writes only the planned range, reads back to verify, rolls back on mismatch/failure, and appends to `write_audit.jsonl`.
- Backups CSV/XLSX force formula cells to text (`quotePrefix` in XLSX, leading `'` in CSV) so Excel does not evaluate them. `list_history`/`undo_plan` support undo and history.

### Frontend (`web/src`)

React 18 + TypeScript + Vite. Key state lives in `FormulaWorkbench.tsx`:

- Field tokens are `contentEditable` spans with `data-*` attributes; `intent.ts` handles serialization/token formatting; `lineage.ts` holds shared `orderSheets`/`hasCross`.
- Targets are a list of `{sheet, column, name, role}`; chip removal syncs the target input to the remaining target or the sheet's next empty column.
- Drafts are persisted in `localStorage` per analysis key (`spreadsheet.token:generated_at`), keyed under `feishu-lineage:draft:<analysisKey>`; switching analysis clears old batch/fields/intent and loads the new draft.
- `SheetPreview.tsx` renders at most 20 rows (12 head + 8 tail) and up to 8 non-empty columns with an in-table omission row.
- `FreshnessBar.tsx` warns after 6h and can check live headers/reanalysis; `WritePanel.tsx` handles header/range/preview/confirmation/apply/backup/undo; `WriteHistory.tsx` lists applied plans.
- Attachments: uploads via `POST /api/uploads`; UI chip/preview shows sent chars and「已截断」matching the backend budget.

### Configuration & paths

- `FEISHU_LINEAGE_HOME` overrides the data home (`fetched.json`, `analysis.json`, `requests/`, `contexts/`, `uploads/`, `write_plans/`, audit).
- `FEISHU_LINEAGE_ANALYSIS` overrides only the analysis file path.
- UI/API binds `127.0.0.1` only; there is no auth/multi-tenancy. Write endpoints are intentionally restricted to localhost UI origins.
- Tests mock `feishu_lineage.fetch.run_cli` / `parse_info`; `tests/fixtures/analysis.json` uses placeholder tokens (`DEMO_TOKEN`) and demo sheets `订单`/`汇总`.

## Conventions & Pitfalls

- Keep prompts compact (compact JSON, no pretty indentation) and don't duplicate prompt content in stored request `context`.
- Keep the workspace clean: generated `web/dist`, `dist/`, `build/`, `*.egg-info`, `work/`, caches are gitignored.
- Docs live in `docs/` (`plugin.md`, `architecture.md`, `feishu-api-notes.md`, `testing.md`); README is the public entry point.
- When changing MCP/tool response shapes or request file schema, update `tests/test_plugin_bridge.py`, `context.py`, `bridge.py`, `mcp_server.py`, and frontend `web/src/types.ts`/`api.ts` together.

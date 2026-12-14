"""MCP server: analyze Feishu spreadsheets and serve the UI's formula queue.

Any MCP-capable agent can use these tools. Formula generation is done by the
calling agent, not by this package.
"""
from __future__ import annotations

from mcp.server.fastmcp import FastMCP

from . import bridge, paths, pipeline
from .context import build_context
from .validate import validate_formula as validate_formula_impl

mcp = FastMCP("feishu-lineage")


def _summary(analysis: dict) -> dict:
    return {
        "title": (analysis.get("spreadsheet") or {}).get("title"),
        "url": (analysis.get("spreadsheet") or {}).get("url"),
        "sheets": [
            {
                "title": s.get("title"),
                "columns": len(s.get("columns") or []),
                "warnings": s.get("warnings") or [],
            }
            for s in analysis.get("sheets") or []
        ],
        "role_counts": (analysis.get("global") or {}).get("role_counts"),
        "warnings": (analysis.get("global") or {}).get("warnings") or [],
        "analysis_path": str(paths.analysis_path()),
    }


@mcp.tool()
def analyze_spreadsheet(
    url: str,
    sheets: str | None = None,
    header_row: int | None = None,
) -> dict:
    """Analyze a Feishu spreadsheet URL and persist the column-level lineage.

    Args:
        url: Feishu spreadsheet URL.
        sheets: optional comma-separated sheet names/IDs; omit for all sheets.
        header_row: optional 1-based header row override.
    """
    data = pipeline.analyze_url(url, sheets=sheets, header_row=header_row)
    return {"ok": True, **_summary(data)}


@mcp.tool()
def list_sheets(url: str) -> dict:
    """List available sheets for a Feishu spreadsheet without reading cells."""
    return pipeline.list_sheets(url)


@mcp.tool()
def get_lineage(sheet: str | None = None) -> dict:
    """Return the current lineage analysis (optionally one sheet)."""
    data = pipeline.load_analysis()
    if sheet:
        data = dict(data)
        data["sheets"] = [
            s for s in data.get("sheets") or [] if s.get("title") == sheet
        ]
    return data


@mcp.tool()
def get_column_context(sheet: str, column: str, intent: str = "") -> dict:
    """Return the schema/formula context for one target column.

    Use this when the user wants a formula but is not driving the web UI.
    """
    data = pipeline.load_analysis()
    target_sheet = next(
        (item for item in data.get("sheets") or [] if item.get("title") == sheet),
        None,
    )
    row = int((target_sheet or {}).get("header_row") or 1) + 1
    return build_context(
        data,
        {"sheet": sheet, "column": column, "row": row},
        [],
        intent,
        analysis_path=paths.analysis_path(),
    )


@mcp.tool()
def list_pending_formula_requests() -> list[dict]:
    """List formula requests created by the web UI and awaiting an agent.

    Workflow: list pending requests -> get_formula_request -> write the formula
    yourself -> submit_formula. Do not call an external LLM from this server.
    """
    return bridge.list_requests("pending")


@mcp.tool()
def get_formula_request(
    request_id: str, include_context: bool = False
) -> dict:
    """Read a formula request and its prompt.

    The prompt already contains the schema, selected fields, attachments and
    user intent. Set include_context=True only when you need the structured
    context fields separately.
    """
    return bridge.get_public_request(request_id, include_context=include_context)


@mcp.tool()
def get_formula_batch(context_id: str) -> dict:
    """Read a multi-target batch with the shared prompt counted once.

    Return `shared_prompt` plus one small `target_prompt` per request. For each
    request, generate with `shared_prompt + "\\n\\n" + target_prompt`, then call
    submit_formula(request_id, ...).
    """
    return bridge.get_batch(context_id)


@mcp.tool()
def submit_formula(
    request_id: str,
    formula: str,
    explanation: str = "",
    assumptions: list[str] | None = None,
    warnings: list[str] | None = None,
    rule_summary: str = "",
    trials: list[dict] | None = None,
) -> dict:
    """Submit a formula for a UI request. The request is validated first."""
    return bridge.submit_formula(
        request_id,
        formula,
        explanation,
        assumptions or [],
        warnings or [],
        rule_summary,
        trials or [],
    )


@mcp.tool()
def validate_formula(sheet: str, column: str, formula: str) -> dict:
    """Validate a formula against the current analysis before submitting."""
    data = pipeline.load_analysis()
    errors, warnings = validate_formula_impl(data, sheet, formula, column)
    return {"ok": not errors, "errors": errors, "warnings": warnings}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()

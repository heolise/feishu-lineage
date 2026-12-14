"""Filesystem layout shared by the CLI, web UI, and MCP server."""
from __future__ import annotations

import os
from pathlib import Path


def home() -> Path:
    """Return the data home (analysis + formula request queue)."""
    value = os.environ.get("FEISHU_LINEAGE_HOME")
    root = Path(value).expanduser() if value else Path.home() / ".feishu-lineage"
    root.mkdir(parents=True, exist_ok=True)
    return root


def analysis_path() -> Path:
    value = os.environ.get("FEISHU_LINEAGE_ANALYSIS")
    return Path(value).expanduser() if value else home() / "analysis.json"


def requests_dir() -> Path:
    path = home() / "requests"
    path.mkdir(parents=True, exist_ok=True)
    return path


def contexts_dir() -> Path:
    path = home() / "contexts"
    path.mkdir(parents=True, exist_ok=True)
    return path

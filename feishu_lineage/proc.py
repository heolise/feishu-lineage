"""Process-launch helpers shared by the CLI and lark-cli wrapper."""
from __future__ import annotations

import os
import shutil
from pathlib import Path


def lark_cli_prefix() -> list[str]:
    """Resolve lark-cli for subprocess use.

    On Windows the PATH entry is a ``.cmd`` shim; prefer the real ``.exe``
    inside the npm package when present so cmd.exe does not rewrite JSON
    arguments, and fall back to ``cmd.exe /c`` for other .cmd/.bat shims.
    """
    exe = shutil.which("lark-cli") or "lark-cli"
    if os.name == "nt":
        candidate = (
            Path(exe).resolve().parent
            / "node_modules"
            / "@larksuite"
            / "cli"
            / "bin"
            / "lark-cli.exe"
        )
        if candidate.exists():
            return [str(candidate)]
        if exe.lower().endswith((".cmd", ".bat")):
            return [os.environ.get("ComSpec", "cmd.exe"), "/c", exe]
    return [exe]

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Start the local Feishu lineage web workbench.

Production mode (default): FastAPI serves the built frontend on one port.
Dev mode: FastAPI (8000) + Vite dev server (5173).

Usage:
  python start_web.py
  python start_web.py --dev
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DIST = WEB / "dist"
PKG_WEB = ROOT / "feishu_lineage" / "web"
NODE = shutil.which("node") or "node"


def npm_prefix() -> list[str]:
    npm = shutil.which("npm") or "npm"
    if os.name == "nt" and npm.lower().endswith((".cmd", ".bat")):
        return [os.environ.get("ComSpec", "cmd.exe"), "/c", npm]
    return [npm]


def ensure_node_modules() -> None:
    if not (WEB / "node_modules").exists():
        print("安装前端依赖（只需一次）...")
        subprocess.run(
            [*npm_prefix(), "install", "--no-audit", "--no-fund"],
            cwd=WEB,
            check=True,
        )


def ensure_build(force: bool = False) -> None:
    if not force and (DIST / "index.html").exists():
        return
    print("构建前端...")
    vite = WEB / "node_modules" / "vite" / "bin" / "vite.js"
    subprocess.run([NODE, str(vite), "build"], cwd=WEB, check=True)


def sync_package_web() -> None:
    """Copy the built frontend into the installed package."""
    if not (DIST / "index.html").exists():
        return
    if PKG_WEB.exists():
        shutil.rmtree(PKG_WEB)
    shutil.copytree(DIST, PKG_WEB)


def start_backend(port: int) -> subprocess.Popen:
    return subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "feishu_lineage.web_api:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
    )


def start_vite() -> subprocess.Popen:
    vite = WEB / "node_modules" / "vite" / "bin" / "vite.js"
    return subprocess.Popen(
        [NODE, str(vite), "--host", "127.0.0.1", "--port", "5173"],
        cwd=WEB,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="启动飞书数据血缘网页工作台")
    ap.add_argument("--dev", action="store_true", help="开发模式：Vite 5173 + 后端 8000")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-open", action="store_true")
    ap.add_argument("--rebuild", action="store_true", help="强制重新构建前端")
    args = ap.parse_args()

    try:
        import feishu_lineage  # noqa: F401
    except ImportError:
        print("请先安装插件包：python -m pip install -e .")
        return 1

    ensure_node_modules()

    procs: list[subprocess.Popen] = []
    if args.dev:
        procs.append(start_backend(args.port))
        procs.append(start_vite())
        url = "http://127.0.0.1:5173"
    else:
        ensure_build(args.rebuild)
        sync_package_web()
        procs.append(start_backend(args.port))
        url = f"http://127.0.0.1:{args.port}"

    print(f"打开 {url}")
    if not args.no_open:
        time.sleep(1.5)
        webbrowser.open(url)

    try:
        while True:
            time.sleep(1)
            if any(p.poll() is not None for p in procs):
                print("某个服务已退出，请检查端口是否被占用。")
                break
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs:
            if p.poll() is None:
                p.terminate()
        print("已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

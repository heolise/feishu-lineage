#!/usr/bin/env python3
# -*- coding: utf-8 -*-
from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .formula import generate_formula, load_analysis

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "web" / "dist"

logger = logging.getLogger("feishu-lineage")

app = FastAPI(title="Feishu Lineage Web", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class Target(BaseModel):
    sheet: str
    column: str
    name: Optional[str] = None
    row: Optional[int] = 2


class FieldRef(BaseModel):
    sheet: str
    column: str
    name: Optional[str] = None


class FormulaRequest(BaseModel):
    target: Target
    fields: list[FieldRef] = Field(default_factory=list)
    intent: str


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/analysis")
def analysis():
    try:
        return load_analysis()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/formula/generate")
def generate(req: FormulaRequest):
    if not req.intent.strip():
        raise HTTPException(status_code=400, detail="请先写一句公式意图")
    try:
        data = load_analysis()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    try:
        return generate_formula(data, req.model_dump())
    except Exception as exc:  # noqa: BLE001
        logger.exception("formula generation failed")
        raise HTTPException(status_code=500, detail=str(exc))


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="static")

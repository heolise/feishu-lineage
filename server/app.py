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
from .formula_validate import validate_request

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
    sheet: str = Field(min_length=1, max_length=200)
    column: str = Field(min_length=1, max_length=10)
    name: Optional[str] = None
    row: Optional[int] = Field(default=2, ge=1, le=1000000)


class FieldRef(BaseModel):
    sheet: str = Field(min_length=1, max_length=200)
    column: str = Field(min_length=1, max_length=10)
    name: Optional[str] = None


class FormulaRequest(BaseModel):
    target: Target
    fields: list[FieldRef] = Field(default_factory=list, max_length=50)
    intent: str = Field(min_length=1, max_length=4000)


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

    request_errors = validate_request(data, req.model_dump())
    if request_errors:
        raise HTTPException(status_code=422, detail="；".join(request_errors))

    try:
        return generate_formula(data, req.model_dump())
    except Exception as exc:  # noqa: BLE001
        logger.exception("formula generation failed")
        raise HTTPException(status_code=500, detail=str(exc))


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="static")

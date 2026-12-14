"""Local web API: bundled UI, analysis, and the agent formula-request bridge."""
from __future__ import annotations

from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from fastapi import Depends, FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import bridge, freshness, paths, pipeline, preview, uploads, write
from .context import build_batch_context, build_context
from .validate import validate_request

DIST = Path(__file__).resolve().parent / "web"
ALLOWED_UI_ORIGINS = {
    "http://127.0.0.1:5173",
    "http://localhost:5173",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
}


def require_ui(request: Request) -> None:
    origin = request.headers.get("origin") or ""
    if origin not in ALLOWED_UI_ORIGINS:
        raise HTTPException(
            status_code=403,
            detail="写入接口只接受本地工作台页面请求",
        )

app = FastAPI(title="Feishu Lineage", version="0.1.0")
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


class AttachmentRef(BaseModel):
    id: Optional[str] = Field(default=None, max_length=100)
    kind: str = Field(default="file", max_length=20)
    name: str = Field(default="", max_length=200)
    mime: Optional[str] = Field(default=None, max_length=200)
    size: Optional[int] = Field(default=None, ge=0)
    path: Optional[str] = Field(default=None, max_length=1000)
    link: Optional[str] = Field(default=None, max_length=2000)
    text: Optional[str] = Field(default=None, max_length=20000)
    text_total_chars: Optional[int] = Field(default=None, ge=0)
    text_truncated: Optional[bool] = None


class FormulaRequest(BaseModel):
    target: Target
    fields: list[FieldRef] = Field(default_factory=list, max_length=50)
    intent: str = Field(min_length=1, max_length=4000)
    attachments: list[AttachmentRef] = Field(default_factory=list, max_length=5)


class BatchFormulaRequest(BaseModel):
    targets: list[Target] = Field(min_length=1, max_length=50)
    fields: list[FieldRef] = Field(default_factory=list, max_length=50)
    intent: str = Field(min_length=1, max_length=4000)
    attachments: list[AttachmentRef] = Field(default_factory=list, max_length=5)


class AnalyzeRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)
    sheets: Optional[str] = Field(default=None, max_length=1000)
    header_row: Optional[int] = Field(default=None, ge=1, le=10000)


class SheetListRequest(BaseModel):
    url: str = Field(min_length=1, max_length=2000)


class SubmitRequest(BaseModel):
    formula: str = Field(min_length=1, max_length=4000)
    rule_summary: str = Field(default="", max_length=4000)
    explanation: str = Field(default="", max_length=4000)
    trials: list[dict] = Field(default_factory=list, max_length=5)
    assumptions: list[str] = Field(default_factory=list, max_length=30)
    warnings: list[str] = Field(default_factory=list, max_length=30)


class WriteCheckRequest(BaseModel):
    target: Target


class WritePlanRequest(BaseModel):
    target: Target
    formula: str = Field(min_length=1, max_length=4000)
    formula_row: int = Field(ge=1, le=1000000)
    start_row: int = Field(ge=1, le=1000000)
    end_row: int = Field(ge=1, le=1000000)
    header: Optional[str] = Field(default=None, max_length=200)


class WriteApplyRequest(BaseModel):
    plan_id: str = Field(min_length=1, max_length=100)
    token: str = Field(min_length=1, max_length=200)
    confirmed: bool = False
    confirmation: str = Field(default="", max_length=200)


class WriteUndoRequest(BaseModel):
    plan_id: str = Field(min_length=1, max_length=100)
    token: str = Field(min_length=1, max_length=200)
    confirmed: bool = True


def _check_feishu_url(url: str) -> None:
    host = (urlparse(url).hostname or "").lower()
    if not (
        host.endswith(".feishu.cn")
        or host == "feishu.cn"
        or host.endswith(".larksuite.com")
        or host == "larksuite.com"
    ):
        raise HTTPException(
            status_code=400,
            detail="只支持飞书电子表格链接（feishu.cn / larksuite.com）",
        )


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/analysis")
def analysis():
    try:
        return pipeline.load_analysis()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/sheets")
def list_sheets(req: SheetListRequest):
    _check_feishu_url(req.url)
    try:
        return pipeline.list_sheets(req.url)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc))


@app.get("/api/analysis/freshness")
def analysis_freshness():
    try:
        analysis = pipeline.load_analysis()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return freshness.check(analysis)


@app.get("/api/preview")
def sheet_preview(sheet: str):
    try:
        analysis = pipeline.load_analysis()
        return preview.classify_sheet(analysis, sheet)
    except preview.PreviewError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/analyze")
def analyze(req: AnalyzeRequest):
    _check_feishu_url(req.url)
    try:
        data = pipeline.analyze_url(
            req.url, sheets=req.sheets, header_row=req.header_row
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=str(exc))
    return {"ok": True, "analysis": data}


@app.post("/api/uploads")
async def upload_file(file: UploadFile = File(...)):
    try:
        return uploads.save_upload(file)
    except uploads.UploadError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/api/formula/requests")
def create_formula_request(req: FormulaRequest):
    try:
        data = pipeline.load_analysis()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    payload = req.model_dump()
    errors = validate_request(data, payload)
    if errors:
        raise HTTPException(status_code=422, detail="；".join(errors))

    try:
        context = build_context(
            data,
            payload["target"],
            payload["fields"],
            payload["intent"],
            analysis_path=paths.analysis_path(),
            attachments=payload.get("attachments") or [],
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    request = bridge.create_request(
        context, analysis_path=paths.analysis_path()
    )
    return {
        "id": request["id"],
        "status": request["status"],
        "prompt": request["prompt"],
    }


@app.post("/api/formula/requests/batch")
def create_formula_requests_batch(req: BatchFormulaRequest):
    try:
        data = pipeline.load_analysis()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))

    payload = req.model_dump()
    try:
        batch_context = build_batch_context(
            data,
            payload["targets"],
            payload["fields"],
            payload["intent"],
            analysis_path=paths.analysis_path(),
            attachments=payload.get("attachments") or [],
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    result = bridge.create_batch(batch_context)
    return {"ok": True, **result}


@app.get("/api/formula/requests/{request_id}")
def get_formula_request(request_id: str):
    try:
        request = bridge.get_public_request(request_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    # The UI polls this endpoint; the schema context is for the agent (MCP).
    return {
        key: value
        for key, value in request.items()
        if key not in ("context", "analysis_path")
    }


@app.post("/api/formula/requests/{request_id}/submit")
def submit_formula(request_id: str, req: SubmitRequest):
    try:
        return bridge.submit_formula(
            request_id,
            req.formula,
            req.explanation,
            req.assumptions,
            req.warnings,
            req.rule_summary,
            req.trials,
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/api/write/check", dependencies=[Depends(require_ui)])
def write_check(req: WriteCheckRequest):
    try:
        analysis = pipeline.load_analysis()
        return write.check_target(analysis, req.target.model_dump())
    except write.WriteError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/api/write/plan", dependencies=[Depends(require_ui)])
def write_plan(req: WritePlanRequest):
    try:
        analysis = pipeline.load_analysis()
        return write.build_plan(
            analysis,
            req.target.model_dump(),
            req.formula,
            req.formula_row,
            req.start_row,
            req.end_row,
            req.header,
        )
    except write.WriteError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/api/write/apply", dependencies=[Depends(require_ui)])
def write_apply(req: WriteApplyRequest):
    try:
        return write.apply_plan(
            req.plan_id, req.token, req.confirmed, req.confirmation
        )
    except write.WriteError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.post("/api/write/undo", dependencies=[Depends(require_ui)])
def write_undo(req: WriteUndoRequest):
    try:
        return write.undo_plan(req.plan_id, req.token, req.confirmed)
    except write.WriteError as exc:
        raise HTTPException(status_code=422, detail=str(exc))


@app.get("/api/write/audit")
def write_audit(limit: int = 20):
    return {"entries": write.read_audit(limit)}


@app.get("/api/write/history")
def write_history(limit: int = 50):
    return {"entries": write.list_history(limit)}


@app.get("/api/write/backup/{plan_id}")
def write_backup_file(plan_id: str, token: str, format: str = "csv"):
    try:
        content, media_type, filename = write.backup_bytes(
            plan_id, token, format
        )
    except write.WriteError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"'
        },
    )


if DIST.exists():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="static")

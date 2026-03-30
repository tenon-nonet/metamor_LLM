import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.api.schemas import FormSubmission, SpreadsheetResult, StructuredOutput
from app.core.config import settings
from app.parsers import UnsupportedFormatError
from app.services import intake as intake_service

intake_router = APIRouter(prefix="/intake", tags=["intake"])
templates = Jinja2Templates(directory="app/templates")


def _col_letter(n: int) -> str:
    """1-indexed 列番号を Excel 形式に変換 (1→A, 27→AA)"""
    result = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


templates.env.filters["col_letter"] = _col_letter


def _respond(request: Request, template: str, context: dict, json_body: Any) -> Response:
    """HTMX リクエストにはテンプレート、それ以外は JSON を返す"""
    if request.headers.get("HX-Request") == "true":
        return templates.TemplateResponse(request, template, context)
    return json_body


@intake_router.get("/", response_class=HTMLResponse)
async def upload_page(request: Request):
    return templates.TemplateResponse(request, "intake/upload.html")


@intake_router.post("/analyze")
async def analyze_document(request: Request, file: UploadFile = File(...)):
    # Content-Length ヘッダーで早期チェック（ボディを読む前に弾く）
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {settings.max_upload_bytes // (1024 * 1024)} MB.",
        )

    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {settings.max_upload_bytes // (1024 * 1024)} MB.",
        )

    try:
        result = await intake_service.analyze(
            filename=file.filename or "unknown",
            content_type=file.content_type or "application/octet-stream",
            data=data,
        )
    except UnsupportedFormatError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except (json.JSONDecodeError, ValidationError):
        raise HTTPException(
            status_code=502,
            detail="LLM returned malformed response — try again or use a different model.",
        )

    if isinstance(result, SpreadsheetResult):
        return _respond(request, "intake/spreadsheet.html", {"result": result}, result)

    return _respond(request, "intake/document.html", {"doc": result}, result)


@intake_router.post("/submit")
async def submit_form(request: Request, submission: FormSubmission):
    output = StructuredOutput(
        title=submission.title,
        submitted_at=datetime.now(timezone.utc),
        render_mode=submission.render_mode,
        data=submission.data,
        tables=submission.tables,
    )
    return _respond(
        request,
        "intake/result.html",
        {"result": output.model_dump(mode="json")},
        output,
    )

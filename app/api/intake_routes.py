import json
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.api.schemas import DocumentAnalysis, DocumentTemplate, FormSubmission, SpreadsheetResult, StructuredOutput
from app.core.config import settings
from app.parsers import UnsupportedFormatError
from app.services import intake as intake_service
from app.services import template_store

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
    saved_templates = template_store.list_all()
    return templates.TemplateResponse(request, "intake/upload.html", {"saved_templates": saved_templates})


@intake_router.post("/analyze")
async def analyze_document(
    request: Request,
    file: UploadFile = File(...),
    template_id: str | None = Form(None),
):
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

    # テンプレートの解決
    tmpl: DocumentTemplate | None = None
    if template_id:
        tmpl = template_store.get(template_id)
        if tmpl is None:
            raise HTTPException(status_code=404, detail="Template not found.")

    try:
        result = await intake_service.analyze(
            filename=file.filename or "unknown",
            content_type=file.content_type or "application/octet-stream",
            data=data,
            template=tmpl,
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

    return _respond(
        request,
        "intake/document.html",
        {"doc": result, "doc_json": result.model_dump(mode="json")},
        result,
    )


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


# --- テンプレート CRUD ---

class SaveTemplateRequest(FormSubmission):
    """FormSubmission + template_name でテンプレート保存"""
    template_name: str


@intake_router.get("/templates", response_class=HTMLResponse)
async def list_templates(request: Request):
    saved = template_store.list_all()
    return _respond(
        request,
        "intake/partials/template_list.html",
        {"saved_templates": saved},
        saved,
    )


@intake_router.post("/templates")
async def save_template(request: Request):
    body = await request.json()
    name = body.get("name", "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="Template name is required.")

    doc_data = body.get("doc")
    if not doc_data:
        raise HTTPException(status_code=422, detail="Document structure is required.")

    try:
        analysis = DocumentAnalysis.model_validate(doc_data)
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=str(e))

    tmpl = template_store.save(name=name, analysis=analysis)
    return _respond(
        request,
        "intake/partials/template_saved.html",
        {"template": tmpl},
        tmpl,
    )


@intake_router.delete("/templates/{template_id}")
async def delete_template(template_id: str):
    if not template_store.delete(template_id):
        raise HTTPException(status_code=404, detail="Template not found.")
    return {"ok": True}

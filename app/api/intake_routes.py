import json
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.api.schemas import DocumentAnalysis, FormSubmission, SpreadsheetResult, StructuredOutput
from app.core.config import settings
from app.parsers import UnsupportedFormatError
from app.services.intake import IntakeService

intake_router = APIRouter(prefix="/intake", tags=["intake"])
templates = Jinja2Templates(directory="app/templates")


def _col_letter(n: int) -> str:
    """1-indexed 列番号をExcel形式のアルファベットに変換 (1→A, 26→Z, 27→AA)"""
    result = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


templates.env.filters["col_letter"] = _col_letter


@intake_router.get("/", response_class=HTMLResponse)
async def upload_page(request: Request):
    return templates.TemplateResponse(request, "intake/upload.html")


@intake_router.post("/analyze")
async def analyze_document(request: Request, file: UploadFile = File(...)):
    data = await file.read()

    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {settings.max_upload_bytes // (1024 * 1024)} MB.",
        )

    try:
        result = await IntakeService().analyze(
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

    is_htmx = request.headers.get("HX-Request") == "true"

    if isinstance(result, SpreadsheetResult):
        if is_htmx:
            return templates.TemplateResponse(
                request, "intake/spreadsheet.html", {"result": result}
            )
        return result

    # DocumentAnalysis
    if is_htmx:
        return templates.TemplateResponse(
            request, "intake/document.html", {"doc": result}
        )
    return result


@intake_router.post("/submit")
async def submit_form(request: Request, submission: FormSubmission):
    output = StructuredOutput(
        title=submission.title,
        submitted_at=datetime.now(timezone.utc),
        render_mode=submission.render_mode,
        data=submission.data,
        tables=submission.tables,
    )

    is_htmx = request.headers.get("HX-Request") == "true"
    if is_htmx:
        return templates.TemplateResponse(
            request, "intake/result.html", {"result": output.model_dump(mode="json")}
        )
    return output

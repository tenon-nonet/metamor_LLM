import json
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.api.schemas import FormSchema, FormSchemaResponse, FormSubmission, StructuredOutput
from app.core.config import settings
from app.parsers import UnsupportedFormatError
from app.services.intake import IntakeService

intake_router = APIRouter(prefix="/intake", tags=["intake"])
templates = Jinja2Templates(directory="app/templates")


@intake_router.get("/", response_class=HTMLResponse)
async def upload_page(request: Request):
    return templates.TemplateResponse("intake/upload.html", {"request": request})


@intake_router.post("/analyze")
async def analyze_document(request: Request, file: UploadFile = File(...)):
    data = await file.read()

    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Maximum size is {settings.max_upload_bytes // (1024*1024)} MB.",
        )

    try:
        service = IntakeService()
        schema = await service.analyze(
            filename=file.filename or "unknown",
            content_type=file.content_type or "application/octet-stream",
            data=data,
        )
    except UnsupportedFormatError as e:
        raise HTTPException(status_code=422, detail=str(e))
    except (json.JSONDecodeError, ValidationError):
        raise HTTPException(
            status_code=502,
            detail="LLM returned malformed schema — try again or use a different model.",
        )

    is_htmx = request.headers.get("HX-Request") == "true"

    if is_htmx:
        return templates.TemplateResponse(
            "intake/schema_preview.html",
            {"request": request, "schema": schema},
        )

    return FormSchemaResponse(
        **schema.model_dump(),
        original_filename=file.filename or "unknown",
        extracted_char_count=len(data),
    )


@intake_router.post("/submit")
async def submit_form(request: Request, submission: FormSubmission):
    result = StructuredOutput(
        form_title=submission.form_schema.form_title,
        submitted_at=datetime.now(timezone.utc),
        data=submission.values,
    )

    is_htmx = request.headers.get("HX-Request") == "true"
    if is_htmx:
        return templates.TemplateResponse(
            "intake/result.html",
            {"request": request, "result": result.model_dump(mode="json")},
        )

    return result

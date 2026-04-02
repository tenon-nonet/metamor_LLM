import asyncio
import hashlib
import io
import json
import logging
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError

from app.api.schemas import DocumentAnalysis, DocumentTemplate, FormSubmission, SpreadsheetResult, StructuredOutput
from app.core.config import settings
from metamor_llm import DocumentIntake
from metamor_llm.models import IntakeResult
from metamor_llm.parsers import UnsupportedFormatError
from app.services import intake as intake_service
from app.services import template_store
from app.services import history_store
from app.services import cache_store
from app.services import webhook

logger = logging.getLogger(__name__)

intake_router = APIRouter(prefix="/intake", tags=["intake"])
templates = Jinja2Templates(directory="app/templates")


def _col_letter(n: int) -> str:
    result = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        result = chr(65 + rem) + result
    return result


templates.env.filters["col_letter"] = _col_letter


def _respond(request: Request, template: str, context: dict, json_body: Any) -> Response:
    if request.headers.get("HX-Request") == "true":
        return templates.TemplateResponse(request, template, context)
    return json_body


def _render_result(result: IntakeResult) -> str:
    """Jinja2 テンプレートで解析結果を HTML 文字列にレンダリングする。"""
    if isinstance(result, SpreadsheetResult):
        tmpl = templates.env.get_template("intake/spreadsheet.html")
        return tmpl.render(result=result)
    tmpl = templates.env.get_template("intake/document.html")
    return tmpl.render(doc=result, doc_json=result.model_dump(mode="json"))


def _file_hash(data: bytes, template_id: str | None) -> str:
    h = hashlib.sha256(data).hexdigest()
    return f"{h}_{template_id or 'none'}"


# ===== アップロードページ =====

@intake_router.get("/", response_class=HTMLResponse)
async def upload_page(request: Request):
    saved_templates = await template_store.list_all()
    return templates.TemplateResponse(request, "intake/upload.html", {"saved_templates": saved_templates})


# ===== SSE 解析エンドポイント =====

# job_id → asyncio.Queue のインメモリストア
_job_queues: dict[str, asyncio.Queue] = {}


@intake_router.post("/analyze/start")
async def analyze_start(
    file: UploadFile = File(...),
    template_id: str | None = Form(None),
):
    """ファイルをアップロードして解析ジョブを開始。job_id を返す。"""
    content_length_header = None  # size check after read
    data = await file.read()
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"ファイルサイズが上限（{settings.max_upload_bytes // (1024*1024)} MB）を超えています。",
        )

    tmpl: DocumentTemplate | None = None
    if template_id:
        tmpl = await template_store.get(template_id)
        if tmpl is None:
            raise HTTPException(status_code=404, detail="テンプレートが見つかりません。")

    job_id = hashlib.sha256(data[:64] + str(id(data)).encode()).hexdigest()[:16]
    queue: asyncio.Queue = asyncio.Queue()
    _job_queues[job_id] = queue

    asyncio.create_task(_analyze_task(
        job_id=job_id,
        filename=file.filename or "unknown",
        content_type=file.content_type or "application/octet-stream",
        data=data,
        tmpl=tmpl,
        cache_key=_file_hash(data, template_id),
    ))

    return {"job_id": job_id}


async def _analyze_task(
    job_id: str,
    filename: str,
    content_type: str,
    data: bytes,
    tmpl: DocumentTemplate | None,
    cache_key: str,
) -> None:
    queue = _job_queues.get(job_id)
    if not queue:
        return

    async def emit(event_type: str, **kwargs):
        await queue.put({"type": event_type, "data": kwargs})

    try:
        await emit("status", message="書類を読み込み中...", step=1, total=3)

        # キャッシュヒット確認
        cached_json = await cache_store.get(cache_key)
        if cached_json:
            result = _parse_cached(cached_json)
            await emit("status", message="キャッシュから取得しました ⚡", step=3, total=3)
            await emit("complete", html=_render_result(result), cached=True)
            return

        await emit("status", message="LLMで書類を解析中...", step=2, total=3)

        result = await intake_service.analyze(
            filename=filename,
            content_type=content_type,
            data=data,
            template=tmpl,
        )

        # キャッシュに保存
        await cache_store.save(cache_key, result)

        await emit("status", message="フォームを生成中...", step=3, total=3)
        await emit("complete", html=_render_result(result), cached=False)

    except UnsupportedFormatError as e:
        await emit("analysis_error", message=str(e))
    except (json.JSONDecodeError, ValidationError) as e:
        logger.error("LLM レスポンス解析失敗: %s", e)
        await emit("analysis_error", message="LLMが不正なレスポンスを返しました。再試行するか別のモデルをお試しください。")
    except Exception as e:
        logger.exception("解析中にエラーが発生しました")
        await emit("analysis_error", message=f"解析中にエラーが発生しました: {e}")
    finally:
        _job_queues.pop(job_id, None)


def _parse_cached(cached_json: dict) -> IntakeResult:
    if cached_json.get("render_mode") == "spreadsheet":
        return SpreadsheetResult.model_validate(cached_json)
    return DocumentAnalysis.model_validate(cached_json)


@intake_router.get("/analyze/events/{job_id}")
async def analyze_events(job_id: str, request: Request):
    """SSE で解析進捗と完了HTMLを配信する。"""
    queue = _job_queues.get(job_id)
    if not queue:
        raise HTTPException(status_code=404, detail="Job not found or already completed.")

    async def generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=120.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue

                payload = json.dumps(event["data"], ensure_ascii=False)
                yield f"event: {event['type']}\ndata: {payload}\n\n"

                if event["type"] in ("complete", "analysis_error"):
                    break
        finally:
            _job_queues.pop(job_id, None)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ===== フォーム送信 =====

@intake_router.post("/submit")
async def submit_form(request: Request, submission: FormSubmission):
    output = StructuredOutput(
        title=submission.title,
        submitted_at=datetime.now(timezone.utc),
        render_mode=submission.render_mode,
        data=submission.data,
        tables=submission.tables,
    )
    record_id = await history_store.save(output)

    payload = output.model_dump(mode="json")
    payload["record_id"] = record_id
    asyncio.create_task(webhook.send(payload))

    return _respond(
        request,
        "intake/result.html",
        {"result": output.model_dump(mode="json"), "record_id": record_id},
        output,
    )


# ===== バッチ処理 =====

_MAX_BATCH_FILES = 10
_batch_job_queues: dict[str, asyncio.Queue] = {}


@intake_router.get("/batch", response_class=HTMLResponse)
async def batch_page(request: Request):
    saved_templates = await template_store.list_all()
    return templates.TemplateResponse(request, "intake/batch.html", {"saved_templates": saved_templates})


@intake_router.post("/batch/start")
async def batch_start(
    files: list[UploadFile] = File(...),
    template_id: str | None = Form(None),
):
    """バッチ解析ジョブを開始。job_id とファイル数を返す。"""
    if len(files) > _MAX_BATCH_FILES:
        raise HTTPException(status_code=422, detail=f"最大 {_MAX_BATCH_FILES} 件まで処理できます。")

    tmpl: DocumentTemplate | None = None
    if template_id:
        tmpl = await template_store.get(template_id)
        if tmpl is None:
            raise HTTPException(status_code=404, detail="テンプレートが見つかりません。")

    file_list = []
    for f in files:
        data = await f.read()
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail=f"「{f.filename}」はサイズ制限を超えています。")
        file_list.append({
            "data": data,
            "filename": f.filename or "unknown",
            "content_type": f.content_type or "application/octet-stream",
        })

    job_id = hashlib.sha256(
        b"".join(f["filename"].encode() for f in file_list) + str(id(file_list)).encode()
    ).hexdigest()[:16]
    queue: asyncio.Queue = asyncio.Queue()
    _batch_job_queues[job_id] = queue

    asyncio.create_task(_batch_task(job_id=job_id, file_list=file_list, tmpl=tmpl))
    return {"job_id": job_id, "file_count": len(file_list)}


async def _batch_task(job_id: str, file_list: list[dict], tmpl: DocumentTemplate | None) -> None:
    queue = _batch_job_queues.get(job_id)
    if not queue:
        return

    async def emit(event_type: str, **kwargs):
        await queue.put({"type": event_type, "data": kwargs})

    results = []
    cfg = settings.to_intake_config()

    async def _process_one(idx: int, f: dict):
        await emit("file_start", index=idx, filename=f["filename"], total=len(file_list))
        try:
            cache_key = _file_hash(f["data"], str(tmpl.id) if tmpl else None)
            cached = await cache_store.get(cache_key)
            if cached:
                result = _parse_cached(cached)
            else:
                result = await intake_service.analyze(
                    filename=f["filename"],
                    content_type=f["content_type"],
                    data=f["data"],
                    template=tmpl,
                )
                await cache_store.save(cache_key, result)
            results.append({"filename": f["filename"], "error": None, "result": result})
            await emit("file_done", index=idx, filename=f["filename"], success=True)
        except Exception as exc:
            results.append({"filename": f["filename"], "error": str(exc), "result": None})
            await emit("file_done", index=idx, filename=f["filename"], success=False, error=str(exc))

    # 最大3並列で処理
    sem = asyncio.Semaphore(3)
    async def _guarded(idx, f):
        async with sem:
            await _process_one(idx, f)

    await asyncio.gather(*[_guarded(i, f) for i, f in enumerate(file_list)])

    tmpl_batch = templates.env.get_template("intake/batch_result.html")
    html = tmpl_batch.render(results=results)
    await emit("batch_complete", html=html, total=len(file_list),
               success=sum(1 for r in results if not r["error"]),
               failed=sum(1 for r in results if r["error"]))
    _batch_job_queues.pop(job_id, None)


@intake_router.get("/batch/events/{job_id}")
async def batch_events(job_id: str, request: Request):
    """バッチ解析の進捗を SSE で配信する。"""
    queue = _batch_job_queues.get(job_id)
    if not queue:
        raise HTTPException(status_code=404, detail="Job not found or already completed.")

    async def generator():
        try:
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=300.0)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                payload = json.dumps(event["data"], ensure_ascii=False)
                yield f"event: {event['type']}\ndata: {payload}\n\n"
                if event["type"] == "batch_complete":
                    break
        finally:
            _batch_job_queues.pop(job_id, None)

    return StreamingResponse(
        generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@intake_router.post("/batch")
async def analyze_batch(
    request: Request,
    files: list[UploadFile] = File(...),
    template_id: str | None = Form(None),
):
    """後方互換: JSON API としてバッチ解析（非 SSE）。"""
    if len(files) > _MAX_BATCH_FILES:
        raise HTTPException(status_code=422, detail=f"最大 {_MAX_BATCH_FILES} 件まで処理できます。")

    tmpl: DocumentTemplate | None = None
    if template_id:
        tmpl = await template_store.get(template_id)
        if tmpl is None:
            raise HTTPException(status_code=404, detail="Template not found.")

    file_list = []
    for f in files:
        data = await f.read()
        if len(data) > settings.max_upload_bytes:
            raise HTTPException(status_code=413, detail=f"「{f.filename}」はサイズ制限を超えています。")
        file_list.append({
            "data": data,
            "filename": f.filename or "unknown",
            "content_type": f.content_type or "application/octet-stream",
        })

    client = DocumentIntake(config=settings.to_intake_config())
    results_raw = await client.analyze_batch(file_list, template=tmpl, max_concurrent=3)

    results = []
    for f, res in zip(file_list, results_raw):
        if isinstance(res, Exception):
            results.append({"filename": f["filename"], "error": str(res), "result": None})
        else:
            results.append({"filename": f["filename"], "error": None, "result": res})

    return [
        {
            "filename": r["filename"],
            "error": r["error"],
            "result": r["result"].model_dump(mode="json") if r["result"] else None,
        }
        for r in results
    ]


# ===== 履歴 =====

_HISTORY_PAGE_SIZE = 20


@intake_router.get("/history", response_class=HTMLResponse)
async def history_page(
    request: Request,
    q: str | None = Query(None),
    page: int = Query(1, ge=1),
):
    all_records = await history_store.list_all(q=q)
    total = len(all_records)
    total_pages = max(1, (total + _HISTORY_PAGE_SIZE - 1) // _HISTORY_PAGE_SIZE)
    page = min(page, total_pages)
    start = (page - 1) * _HISTORY_PAGE_SIZE
    records = all_records[start: start + _HISTORY_PAGE_SIZE]
    return templates.TemplateResponse(request, "intake/history.html", {
        "records": records,
        "q": q or "",
        "page": page,
        "total_pages": total_pages,
        "total": total,
    })


@intake_router.get("/history/{record_id}", response_class=HTMLResponse)
async def history_detail(request: Request, record_id: str):
    record = await history_store.get(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found.")
    return _respond(request, "intake/history_detail.html", {"record": record}, record)


@intake_router.delete("/history/{record_id}")
async def delete_history_record(record_id: str):
    if not await history_store.delete(record_id):
        raise HTTPException(status_code=404, detail="Record not found.")
    return {"ok": True}


@intake_router.get("/history/{record_id}/export/xlsx")
async def export_history_xlsx(record_id: str):
    """履歴レコードを Excel (.xlsx) としてダウンロードする。"""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment

    record = await history_store.get(record_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Record not found.")

    wb = openpyxl.Workbook()
    wb.remove(wb.active)  # デフォルトシートを削除

    accent = "4F46E5"
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill("solid", fgColor=accent)

    # ===== フィールドシート =====
    if record.get("data"):
        ws_fields = wb.create_sheet("フィールド")
        ws_fields.append(["フィールド名", "値"])
        for cell in ws_fields[1]:
            cell.font = header_font
            cell.fill = header_fill
        for k, v in record["data"].items():
            ws_fields.append([k, str(v) if v is not None else ""])
        ws_fields.column_dimensions["A"].width = 28
        ws_fields.column_dimensions["B"].width = 40

    # ===== テーブルシート（テーブルごとに1シート）=====
    if record.get("tables"):
        for label, rows in record["tables"].items():
            safe_name = label[:31].replace("/", "-").replace("\\", "-").replace("?", "").replace("*", "").replace("[", "").replace("]", "").replace(":", "")
            ws = wb.create_sheet(safe_name or "テーブル")
            for ri, row in enumerate(rows):
                ws.append([str(c) if c is not None else "" for c in row])
                if ri == 0:  # 先頭行をヘッダーとしてスタイル
                    for cell in ws[1]:
                        cell.font = header_font
                        cell.fill = header_fill
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = 20

    if not wb.sheetnames:
        ws = wb.create_sheet("データなし")
        ws.append(["このレコードにはエクスポートするデータがありません"])

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    safe_title = record["title"].replace("/", "-")[:50]
    filename = f"{safe_title}.xlsx"

    return Response(
        content=buf.read(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ===== キャッシュ管理 =====

@intake_router.delete("/cache")
async def clear_cache():
    """全解析キャッシュを削除する。"""
    count = await cache_store.clear_all()
    return {"ok": True, "deleted": count}


# ===== テンプレート CRUD =====

@intake_router.get("/templates", response_class=HTMLResponse)
async def list_templates(request: Request):
    saved = await template_store.list_all()
    return _respond(request, "intake/partials/template_list.html", {"saved_templates": saved}, saved)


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

    tmpl = await template_store.save(name=name, analysis=analysis)
    return _respond(request, "intake/partials/template_saved.html", {"template": tmpl}, tmpl)


@intake_router.delete("/templates/{template_id}")
async def delete_template(template_id: str):
    if not await template_store.delete_template(template_id):
        raise HTTPException(status_code=404, detail="Template not found.")
    return {"ok": True}

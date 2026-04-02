import logging

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi import Request
from langchain_core.messages import HumanMessage, SystemMessage

from app.api.schemas import (
    GenerateRequest, GenerateResponse, HealthResponse, OllamaModelInfo,
)
from app.core.config import settings
from app.core.llm import get_chat_llm
from app.db import AsyncSessionLocal

logger = logging.getLogger(__name__)
router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


async def _check_ollama() -> tuple[bool, list[OllamaModelInfo], set[str]]:
    """Ollama の疎通確認とモデル一覧を取得する。"""
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{settings.ollama_base_url}/api/tags")
            resp.raise_for_status()
            data = resp.json()
        models = []
        running_names: set[str] = set()
        for m in data.get("models", []):
            size_bytes = m.get("size", 0)
            models.append(OllamaModelInfo(
                name=m["name"],
                size_gb=round(size_bytes / 1024**3, 2) if size_bytes else None,
                modified_at=m.get("modified_at", "")[:10],
            ))
        # 実行中モデル一覧
        try:
            ps = await client.get(f"{settings.ollama_base_url}/api/ps")
            for m in ps.json().get("models", []):
                running_names.add(m.get("name", ""))
        except Exception:
            pass
        return True, models, running_names
    except Exception as exc:
        logger.warning("Ollama 疎通確認失敗: %s", exc)
        return False, [], set()


async def _check_db() -> bool:
    try:
        from sqlalchemy import text
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


@router.get("/health", response_model=HealthResponse)
async def health_check():
    ollama_ok, models, running = await _check_ollama()
    db_ok = await _check_db()

    model_loaded = any(settings.ollama_model in n for n in running)
    vision_loaded = any(settings.vision_model in n for n in running)

    if not ollama_ok or not db_ok:
        status = "error"
    elif not models:
        status = "degraded"
    else:
        status = "ok"

    return HealthResponse(
        status=status,
        ollama_reachable=ollama_ok,
        model=settings.ollama_model,
        vision_model=settings.vision_model,
        ollama_url=settings.ollama_base_url,
        available_models=models,
        model_loaded=model_loaded,
        vision_model_loaded=vision_loaded,
        db_ok=db_ok,
    )


@router.get("/health/ui", response_class=HTMLResponse)
async def health_ui(request: Request):
    """ヘルスチェック情報を HTML で表示する。"""
    health = await health_check()
    return templates.TemplateResponse(
        request, "health.html", {"health": health.model_dump()}
    )


@router.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest):
    try:
        llm = get_chat_llm(temperature=request.temperature)
        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))
        response = await llm.ainvoke(messages)
        return GenerateResponse(text=response.content, model=settings.ollama_model)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

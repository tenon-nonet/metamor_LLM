from fastapi import APIRouter, HTTPException
from langchain_core.messages import HumanMessage, SystemMessage

from app.api.schemas import GenerateRequest, GenerateResponse, HealthResponse
from app.core.config import settings
from app.core.llm import get_chat_llm

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
async def health_check():
    return HealthResponse(
        status="ok",
        model=settings.ollama_model,
        ollama_url=settings.ollama_base_url,
    )


@router.post("/generate", response_model=GenerateResponse)
async def generate(request: GenerateRequest):
    try:
        llm = get_chat_llm()
        llm.temperature = request.temperature

        messages = []
        if request.system_prompt:
            messages.append(SystemMessage(content=request.system_prompt))
        messages.append(HumanMessage(content=request.prompt))

        response = await llm.ainvoke(messages)
        return GenerateResponse(
            text=response.content,
            model=settings.ollama_model,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

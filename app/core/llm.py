# metamor_llm ライブラリへの再エクスポート（後方互換）
# 直接 LLM インスタンスが必要な場合は metamor_llm.intake._make_llm を使うこと
from langchain_ollama import ChatOllama

from app.core.config import settings


def _make_llm(model: str, temperature: float = 0.7) -> ChatOllama:
    return ChatOllama(
        base_url=settings.ollama_base_url,
        model=model,
        temperature=temperature,
    )


def get_chat_llm(temperature: float = 0.7) -> ChatOllama:
    return _make_llm(settings.ollama_model, temperature)


def get_vision_llm(temperature: float = 0.1) -> ChatOllama:
    return _make_llm(settings.vision_model, temperature)

from langchain_ollama import OllamaLLM
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from app.core.config import settings


def get_llm() -> OllamaLLM:
    return OllamaLLM(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
    )


def get_chat_llm() -> ChatOllama:
    return ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.ollama_model,
    )


def get_vision_llm() -> ChatOllama:
    return ChatOllama(
        base_url=settings.ollama_base_url,
        model=settings.vision_model,
    )

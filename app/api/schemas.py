"""FastAPI アプリ固有のスキーマ。
コアモデルは metamor_llm.models からインポートして再エクスポートする。
"""

from typing import Any, Literal

from pydantic import BaseModel, Field

# metamor_llm のコアモデルを再エクスポート（後方互換）
from metamor_llm.models import (  # noqa: F401
    DocumentAnalysis,
    DocumentField,
    DocumentSection,
    DocumentTemplate,
    IntakeResult,
    SpreadsheetResult,
    SpreadsheetSheet,
    TemplateSection,
)


# ===== 汎用生成 =====

class GenerateRequest(BaseModel):
    prompt: str = Field(..., description="ユーザーからの入力テキスト")
    system_prompt: str | None = Field(None, description="システムプロンプト（省略可）")
    temperature: float = Field(0.7, ge=0.0, le=2.0, description="生成温度")


class GenerateResponse(BaseModel):
    text: str = Field(..., description="LLMの生成テキスト")
    model: str = Field(..., description="使用したモデル名")


class OllamaModelInfo(BaseModel):
    name: str
    size_gb: float | None = None
    modified_at: str | None = None


class HealthResponse(BaseModel):
    status: str                        # "ok" | "degraded" | "error"
    ollama_reachable: bool
    model: str
    vision_model: str
    ollama_url: str
    available_models: list[OllamaModelInfo] = []
    model_loaded: bool = False
    vision_model_loaded: bool = False
    db_ok: bool = True
    version: str = "0.2.0"


# ===== 送信 / 出力 =====

class FormSubmission(BaseModel):
    render_mode: Literal["spreadsheet", "document"]
    title: str
    data: dict[str, Any]
    tables: dict[str, list[list[str]]] = {}


class StructuredOutput(BaseModel):
    title: str
    submitted_at: Any  # datetime
    render_mode: Literal["spreadsheet", "document"]
    data: dict[str, Any]
    tables: dict[str, list[list[str]]] = {}

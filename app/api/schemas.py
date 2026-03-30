from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# --- テンプレート ---

class TemplateSection(BaseModel):
    """値を持たないDocumentSectionのスケルトン（テンプレート保存用）"""
    type: Literal["fields", "table", "text"]
    label: str | None = None
    items: list[dict] = []      # {name, label, type, required}
    headers: list[str] = []     # テーブルのヘッダーのみ（行データなし）


class DocumentTemplate(BaseModel):
    id: str
    name: str
    created_at: datetime
    title: str
    sections: list[TemplateSection]


# --- 汎用生成 ---

class GenerateRequest(BaseModel):
    prompt: str = Field(..., description="ユーザーからの入力テキスト")
    system_prompt: str | None = Field(None, description="システムプロンプト（省略可）")
    temperature: float = Field(0.7, ge=0.0, le=2.0, description="生成温度")


class GenerateResponse(BaseModel):
    text: str = Field(..., description="LLMの生成テキスト")
    model: str = Field(..., description="使用したモデル名")


class HealthResponse(BaseModel):
    status: str
    model: str
    ollama_url: str


# --- スプレッドシート ---

class SpreadsheetSheet(BaseModel):
    name: str
    rows: list[list[str]]


class SpreadsheetResult(BaseModel):
    render_mode: Literal["spreadsheet"] = "spreadsheet"
    filename: str
    sheets: list[SpreadsheetSheet]


# --- ドキュメント解析 ---

class DocumentField(BaseModel):
    name: str
    label: str
    type: Literal["text", "number", "email", "date", "textarea", "phone"] = "text"
    value: str | None = None
    required: bool = False


class DocumentSection(BaseModel):
    type: Literal["fields", "table", "text"]
    label: str | None = None
    items: list[DocumentField] = []
    headers: list[str] = []
    rows: list[list[str]] = []
    content: str = ""


class DocumentAnalysis(BaseModel):
    render_mode: Literal["document"] = "document"
    title: str
    sections: list[DocumentSection]


# --- 送信 / 出力 ---

class FormSubmission(BaseModel):
    render_mode: Literal["spreadsheet", "document"]
    title: str
    data: dict[str, Any]
    tables: dict[str, list[list[str]]] = {}


class StructuredOutput(BaseModel):
    title: str
    submitted_at: datetime
    render_mode: Literal["spreadsheet", "document"]
    data: dict[str, Any]
    tables: dict[str, list[list[str]]] = {}

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


# --- 既存スキーマ ---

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


# --- スプレッドシートスキーマ ---

class SpreadsheetSheet(BaseModel):
    name: str
    rows: list[list[str]]


class SpreadsheetResult(BaseModel):
    render_mode: Literal["spreadsheet"] = "spreadsheet"
    filename: str
    sheets: list[SpreadsheetSheet]


# --- ドキュメント解析スキーマ ---

class DocumentField(BaseModel):
    name: str                       # snake_case キー
    label: str                      # 表示ラベル
    type: Literal["text", "number", "email", "date", "textarea", "phone"] = "text"
    value: str | None = None        # 書類から抽出した値
    required: bool = False


class DocumentSection(BaseModel):
    type: Literal["fields", "table", "text"]
    label: str | None = None
    # fields セクション用
    items: list[DocumentField] = []
    # table セクション用
    headers: list[str] = []
    rows: list[list[str]] = []
    # text セクション用
    content: str = ""


class DocumentAnalysis(BaseModel):
    render_mode: Literal["document"] = "document"
    title: str
    sections: list[DocumentSection]


# --- サブミット / 出力スキーマ ---

class FormSubmission(BaseModel):
    render_mode: str
    title: str
    data: dict[str, Any]            # フォームデータ（key: value）
    tables: dict[str, list[list[str]]] = {}  # テーブルデータ（section_label: rows）


class StructuredOutput(BaseModel):
    title: str
    submitted_at: datetime
    render_mode: str
    data: dict[str, Any]
    tables: dict[str, list[list[str]]] = {}


# --- 後方互換（既存の /generate 用途向け） ---

class FieldValidation(BaseModel):
    min_length: int | None = None
    max_length: int | None = None
    min: float | None = None
    max: float | None = None
    pattern: str | None = None


class FieldSchema(BaseModel):
    name: str
    label: str
    type: Literal["text", "number", "email", "date", "select", "textarea", "checkbox", "phone"]
    required: bool = True
    placeholder: str | None = None
    options: list[str] = []
    validation: FieldValidation = Field(default_factory=FieldValidation)
    section: str | None = None

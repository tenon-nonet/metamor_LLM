"""metamor-llm パブリックデータモデル。"""

from typing import Any, Literal

from pydantic import BaseModel, Field


# ===== テンプレート =====

class TemplateSection(BaseModel):
    """値を持たない DocumentSection のスケルトン（テンプレート保存用）。"""
    type: Literal["fields", "table", "text"]
    label: str | None = None
    items: list[dict] = []    # {name, label, type, required}
    headers: list[str] = []   # テーブルのヘッダーのみ（行データなし）


class DocumentTemplate(BaseModel):
    id: str
    name: str
    created_at: Any  # datetime（ライブラリ側はシリアライズ形式を問わない）
    title: str
    sections: list[TemplateSection]


# ===== スプレッドシート =====

class SpreadsheetSheet(BaseModel):
    name: str
    rows: list[list[str]]


class SpreadsheetResult(BaseModel):
    render_mode: Literal["spreadsheet"] = "spreadsheet"
    filename: str
    sheets: list[SpreadsheetSheet]


# ===== ドキュメント解析 =====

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
    content: str | None = None


class DocumentAnalysis(BaseModel):
    render_mode: Literal["document"] = "document"
    title: str
    sections: list[DocumentSection]


# ===== 型エイリアス =====

IntakeResult = SpreadsheetResult | DocumentAnalysis

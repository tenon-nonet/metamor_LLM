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


# --- 書類取り込みスキーマ ---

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


class FormSchema(BaseModel):
    form_title: str
    form_description: str
    fields: list[FieldSchema]
    extracted_values: dict[str, Any] = Field(default_factory=dict)


class FormSchemaResponse(FormSchema):
    original_filename: str
    extracted_char_count: int


class FormSubmission(BaseModel):
    form_schema: FormSchema
    values: dict[str, Any]


class StructuredOutput(BaseModel):
    form_title: str
    submitted_at: datetime
    data: dict[str, Any]

from pydantic import BaseModel, Field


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

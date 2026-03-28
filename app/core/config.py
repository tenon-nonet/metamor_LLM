from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # アプリ設定
    app_name: str = "metamor-LLM"
    debug: bool = False

    # Ollama設定
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"

    # API設定
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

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

    # 書類取り込み設定
    upload_dir: str = "uploads"
    templates_dir: str = "data/templates"
    max_upload_bytes: int = 20 * 1024 * 1024  # 20MB
    intake_max_text_chars: int = 12000
    tesseract_cmd: str = "tesseract"

    # Vision LLM設定（画像・スキャン書類用）
    vision_model: str = "qwen2.5vl:7b"
    vision_max_image_side: int = 1500  # 送信前にリサイズする最長辺（px）

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()

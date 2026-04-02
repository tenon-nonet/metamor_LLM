"""FastAPI アプリ用の設定。metamor_llm.IntakeConfig を .env から初期化する。"""

from pydantic_settings import BaseSettings, SettingsConfigDict

from metamor_llm.config import IntakeConfig


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    # アプリ設定
    app_name: str = "metamor-LLM"
    debug: bool = False

    # Ollama設定
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    vision_model: str = "qwen2.5vl:7b"
    vision_max_image_side: int = 1500

    # API設定
    api_host: str = "0.0.0.0"
    api_port: int = 8000

    # DB設定（DATABASE_URLで切り替え: sqlite+aiosqlite / postgresql+asyncpg）
    database_url: str = "sqlite+aiosqlite:///data/metamor.db"

    # キャッシュ設定
    cache_ttl_hours: int = 24  # 0 で無期限

    # 書類取り込み設定
    upload_dir: str = "uploads"
    templates_dir: str = "data/templates"
    history_dir: str = "data/history"
    max_upload_bytes: int = 20 * 1024 * 1024  # 20MB
    intake_max_text_chars: int = 12000
    tesseract_cmd: str = "tesseract"

    # LLM速度チューニング
    llm_num_predict: int = 4096   # 最大出力トークン数（-1で無制限）
    llm_num_ctx: int = 8192       # コンテキストウィンドウサイズ
    llm_keep_alive: str = "10m"   # Ollamaモデルのメモリ保持時間

    # Webhook設定
    webhook_url: str | None = None
    webhook_secret: str | None = None  # X-Webhook-Secret ヘッダー用

    def to_intake_config(self) -> IntakeConfig:
        """metamor_llm ライブラリ用の IntakeConfig に変換する。"""
        return IntakeConfig(
            ollama_url=self.ollama_base_url,
            model=self.ollama_model,
            vision_model=self.vision_model,
            max_text_chars=self.intake_max_text_chars,
            vision_max_image_side=self.vision_max_image_side,
            num_predict=self.llm_num_predict,
            num_ctx=self.llm_num_ctx,
            keep_alive=self.llm_keep_alive,
        )


settings = Settings()

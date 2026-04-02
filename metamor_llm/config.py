"""metamor-llm ライブラリ設定。

ライブラリとして使う場合は `IntakeConfig` を直接インスタンス化して渡す。
FastAPI アプリ側では pydantic-settings の `AppSettings` を使う。
"""

from dataclasses import dataclass, field


@dataclass
class IntakeConfig:
    """DocumentIntake の動作設定。"""

    ollama_url: str = "http://localhost:11434"
    """Ollama サーバーの URL。"""

    model: str = "llama3.2"
    """テキスト解析に使用する Ollama モデル名。"""

    vision_model: str = "qwen2.5vl:7b"
    """画像解析に使用する Vision Ollama モデル名。"""

    max_text_chars: int = 12_000
    """LLM へ送信するテキストの最大文字数。超過分は先頭70%＋末尾30%でサンプリング。"""

    vision_max_image_side: int = 1500
    """Vision LLM 送信前に画像をリサイズする最長辺（px）。"""

    llm_temperature: float = 0.7
    """通常テキスト解析の LLM 温度パラメータ。"""

    template_temperature: float = 0.1
    """テンプレートを使った値抽出時の LLM 温度パラメータ（低い方が安定）。"""

    retry_attempts: int = 3
    """LLM 呼び出し失敗時の最大リトライ回数。"""

    retry_delay: float = 1.0
    """リトライ初回待機秒数（以降は倍増）。"""

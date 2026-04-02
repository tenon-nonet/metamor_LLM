"""metamor-llm: ローカルLLMを使った書類自動解析ライブラリ。

使用例::

    import asyncio
    from metamor_llm import DocumentIntake

    client = DocumentIntake(model="qwen2.5:7b")

    # 非同期
    result = await client.analyze(data=pdf_bytes, filename="invoice.pdf")

    # 同期
    result = client.analyze_sync(data=pdf_bytes, filename="invoice.pdf")

    # バッチ処理
    results = await client.analyze_batch([
        {"data": bytes1, "filename": "doc1.pdf"},
        {"data": bytes2, "filename": "doc2.docx"},
    ])
"""

import asyncio
from typing import Any

from metamor_llm.config import IntakeConfig
from metamor_llm.intake import analyze as _analyze
from metamor_llm.models import (
    DocumentAnalysis,
    DocumentField,
    DocumentSection,
    DocumentTemplate,
    IntakeResult,
    SpreadsheetResult,
    SpreadsheetSheet,
    TemplateSection,
)
from metamor_llm.parsers import UnsupportedFormatError

__all__ = [
    "DocumentIntake",
    "IntakeConfig",
    "DocumentAnalysis",
    "DocumentField",
    "DocumentSection",
    "DocumentTemplate",
    "SpreadsheetResult",
    "SpreadsheetSheet",
    "TemplateSection",
    "IntakeResult",
    "UnsupportedFormatError",
]

__version__ = "0.2.0"


class DocumentIntake:
    """書類を解析してフォーム構造を返すメインクライアント。

    Args:
        ollama_url: Ollama サーバーの URL（デフォルト: http://localhost:11434）
        model: テキスト解析モデル（デフォルト: llama3.2）
        vision_model: 画像解析モデル（デフォルト: qwen2.5vl:7b）
        config: 詳細設定。指定した場合は他のパラメータより優先される。
    """

    def __init__(
        self,
        ollama_url: str = "http://localhost:11434",
        model: str = "llama3.2",
        vision_model: str = "qwen2.5vl:7b",
        max_text_chars: int = 12_000,
        config: IntakeConfig | None = None,
    ):
        self.config = config or IntakeConfig(
            ollama_url=ollama_url,
            model=model,
            vision_model=vision_model,
            max_text_chars=max_text_chars,
        )

    async def analyze(
        self,
        data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
        template: DocumentTemplate | None = None,
    ) -> IntakeResult:
        """単一ファイルを解析する（非同期）。

        Args:
            data: ファイルのバイト列
            filename: ファイル名（拡張子を含む）
            content_type: MIMEタイプ（省略時は拡張子から推定）
            template: 既存のテンプレートを使って高速・高精度に抽出する場合に指定

        Returns:
            DocumentAnalysis（文書）または SpreadsheetResult（表計算）
        """
        return await _analyze(
            filename=filename,
            content_type=content_type,
            data=data,
            cfg=self.config,
            template=template,
        )

    def analyze_sync(
        self,
        data: bytes,
        filename: str,
        content_type: str = "application/octet-stream",
        template: DocumentTemplate | None = None,
    ) -> IntakeResult:
        """単一ファイルを解析する（同期版）。

        既存のイベントループがない環境（スクリプト、Jupyter等）での使用に適している。
        FastAPI等の非同期フレームワーク内では analyze() を使うこと。
        """
        return asyncio.run(self.analyze(data, filename, content_type, template))

    async def analyze_batch(
        self,
        files: list[dict[str, Any]],
        template: DocumentTemplate | None = None,
        max_concurrent: int = 3,
    ) -> list[IntakeResult | Exception]:
        """複数ファイルを並列解析する（非同期）。

        Args:
            files: 各要素は {"data": bytes, "filename": str, "content_type": str(省略可)} の辞書
            template: 全ファイルに共通で適用するテンプレート（任意）
            max_concurrent: 同時処理数の上限（デフォルト: 3）

        Returns:
            入力と同じ順序の結果リスト。失敗した場合はその要素が Exception になる。
        """
        semaphore = asyncio.Semaphore(max_concurrent)

        async def _bounded(f: dict) -> IntakeResult | Exception:
            async with semaphore:
                try:
                    return await _analyze(
                        filename=f["filename"],
                        content_type=f.get("content_type", "application/octet-stream"),
                        data=f["data"],
                        cfg=self.config,
                        template=template,
                    )
                except Exception as exc:
                    return exc

        return await asyncio.gather(*[_bounded(f) for f in files])

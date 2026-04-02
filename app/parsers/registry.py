# metamor_llm ライブラリへの再エクスポート（後方互換）
from metamor_llm.parsers.registry import (
    EXTENSION_REGISTRY,
    MIME_REGISTRY,
    parse_document,
)

__all__ = ["MIME_REGISTRY", "EXTENSION_REGISTRY", "parse_document"]

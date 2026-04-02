# metamor_llm ライブラリへの再エクスポート（後方互換）
from metamor_llm.parsers import ParseResult, UnsupportedFormatError, parse_document

__all__ = ["parse_document", "ParseResult", "UnsupportedFormatError"]

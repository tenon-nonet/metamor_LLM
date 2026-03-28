from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class UnsupportedFormatError(ValueError):
    pass


@dataclass
class ParseResult:
    text: str
    metadata: dict = field(default_factory=dict)
    render_mode: str = "document"   # "document" | "spreadsheet"
    structured: dict | None = None  # spreadsheetモード時のシート/行データ


class BaseParser(ABC):
    @abstractmethod
    def parse(self, data: bytes) -> ParseResult:
        pass

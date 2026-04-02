from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Literal


class UnsupportedFormatError(ValueError):
    pass


@dataclass
class ParseResult:
    text: str
    metadata: dict = field(default_factory=dict)
    render_mode: Literal["document", "spreadsheet", "vision"] = "document"
    structured: dict | None = None


class BaseParser(ABC):
    @abstractmethod
    def parse(self, data: bytes) -> ParseResult:
        pass

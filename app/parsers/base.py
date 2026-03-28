from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class UnsupportedFormatError(ValueError):
    pass


@dataclass
class ParseResult:
    text: str
    metadata: dict = field(default_factory=dict)


class BaseParser(ABC):
    @abstractmethod
    def parse(self, data: bytes) -> ParseResult:
        pass

from metamor_llm.parsers.base import BaseParser, ParseResult


class PlainTextParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        text = data.decode("utf-8", errors="replace")
        return ParseResult(text=text, metadata={"chars": len(text)})

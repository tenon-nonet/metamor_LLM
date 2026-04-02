import io

from pypdf import PdfReader

from metamor_llm.parsers.base import BaseParser, ParseResult


class PdfParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        reader = PdfReader(io.BytesIO(data))
        pages_text = []
        for page in reader.pages:
            page_text = page.extract_text() or ""
            if page_text.strip():
                pages_text.append(page_text)
        return ParseResult(
            text="\n\n".join(pages_text),
            metadata={"pages": len(reader.pages)},
        )

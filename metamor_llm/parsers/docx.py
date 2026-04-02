import io

from docx import Document

from metamor_llm.parsers.base import BaseParser, ParseResult


class DocxParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        doc = Document(io.BytesIO(data))
        lines = []

        for para in doc.paragraphs:
            if para.text.strip():
                lines.append(para.text)

        for table in doc.tables:
            for row in table.rows:
                cell_texts = [cell.text.strip() for cell in row.cells]
                lines.append("\t".join(cell_texts))

        return ParseResult(
            text="\n".join(lines),
            metadata={"paragraphs": len(doc.paragraphs), "tables": len(doc.tables)},
        )

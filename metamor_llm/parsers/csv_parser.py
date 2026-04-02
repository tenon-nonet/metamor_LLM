import csv
import io

from metamor_llm.parsers.base import BaseParser, ParseResult


class CsvParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        text_io = io.StringIO(data.decode("utf-8-sig", errors="replace"))
        reader = csv.reader(text_io)
        rows = [row for row in reader if any(c.strip() for c in row)]

        return ParseResult(
            text="\n".join("\t".join(r) for r in rows),
            metadata={"rows": len(rows)},
            render_mode="spreadsheet",
            structured={"sheets": [{"name": "Sheet1", "rows": rows}]},
        )

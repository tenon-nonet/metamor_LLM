import csv
import io

from app.parsers.base import BaseParser, ParseResult


class CsvParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        text_io = io.StringIO(data.decode("utf-8-sig", errors="replace"))
        reader = csv.DictReader(text_io)
        rows = list(reader)
        if not rows:
            return ParseResult(text="", metadata={"rows": 0, "columns": []})

        headers = list(rows[0].keys())
        lines = ["\t".join(headers)]
        for row in rows:
            lines.append("\t".join(str(v) for v in row.values()))

        return ParseResult(
            text="\n".join(lines),
            metadata={"rows": len(rows), "columns": headers},
        )

import io

from openpyxl import load_workbook

from app.parsers.base import BaseParser, ParseResult


class XlsxParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheet_blocks = []
        sheet_names = wb.sheetnames

        for sheet_name in sheet_names:
            ws = wb[sheet_name]
            rows = []
            for row in ws.iter_rows():
                cells = [str(cell.value) if cell.value is not None else "" for cell in row]
                if any(c.strip() for c in cells):
                    rows.append("\t".join(cells))
            if rows:
                sheet_blocks.append(f"[{sheet_name}]\n" + "\n".join(rows))

        wb.close()
        return ParseResult(
            text="\n\n---\n\n".join(sheet_blocks),
            metadata={"sheets": sheet_names},
        )

import io

from openpyxl import load_workbook

from app.parsers.base import BaseParser, ParseResult


class XlsxParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        sheets = []
        text_blocks = []

        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = []
            for row in ws.iter_rows():
                cells = [str(cell.value) if cell.value is not None else "" for cell in row]
                # 末尾の空セルを除去
                while cells and cells[-1] == "":
                    cells.pop()
                if any(c.strip() for c in cells):
                    rows.append(cells)

            sheets.append({"name": sheet_name, "rows": rows})
            if rows:
                text_blocks.append(f"[{sheet_name}]\n" + "\n".join("\t".join(r) for r in rows))

        wb.close()
        return ParseResult(
            text="\n\n---\n\n".join(text_blocks),
            metadata={"sheets": [s["name"] for s in sheets]},
            render_mode="spreadsheet",
            structured={"sheets": sheets},
        )

from app.parsers.base import BaseParser, ParseResult, UnsupportedFormatError
from app.parsers.csv_parser import CsvParser
from app.parsers.docx import DocxParser
from app.parsers.image import ImageParser
from app.parsers.pdf import PdfParser
from app.parsers.pptx import PptxParser
from app.parsers.text import PlainTextParser
from app.parsers.xlsx import XlsxParser

_IMAGE_MIMES = ["image/jpeg", "image/png", "image/tiff", "image/bmp", "image/webp"]
_IMAGE_EXTS = [".jpg", ".jpeg", ".png", ".tiff", ".tif", ".bmp", ".webp"]

MIME_REGISTRY: dict[str, type[BaseParser]] = {
    "application/pdf": PdfParser,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": DocxParser,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": XlsxParser,
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": PptxParser,
    "text/csv": CsvParser,
    "application/csv": CsvParser,
    "text/plain": PlainTextParser,
    **{m: ImageParser for m in _IMAGE_MIMES},
}

EXTENSION_REGISTRY: dict[str, type[BaseParser]] = {
    ".pdf": PdfParser,
    ".docx": DocxParser,
    ".xlsx": XlsxParser,
    ".pptx": PptxParser,
    ".csv": CsvParser,
    ".txt": PlainTextParser,
    **{e: ImageParser for e in _IMAGE_EXTS},
}


def parse_document(filename: str, content_type: str, data: bytes) -> ParseResult:
    parser_cls = MIME_REGISTRY.get(content_type.split(";")[0].strip())

    if parser_cls is None:
        ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        parser_cls = EXTENSION_REGISTRY.get(ext)

    if parser_cls is None:
        raise UnsupportedFormatError(
            f"Unsupported file format: '{filename}' (content-type: {content_type})"
        )

    return parser_cls().parse(data)

from metamor_llm.parsers.base import BaseParser, ParseResult, UnsupportedFormatError
from metamor_llm.parsers.csv_parser import CsvParser
from metamor_llm.parsers.docx import DocxParser
from metamor_llm.parsers.image import ImageParser
from metamor_llm.parsers.pdf import PdfParser
from metamor_llm.parsers.pptx import PptxParser
from metamor_llm.parsers.text import PlainTextParser
from metamor_llm.parsers.xlsx import XlsxParser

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


def parse_document(
    filename: str,
    content_type: str,
    data: bytes,
    vision_max_image_side: int = 1500,
) -> ParseResult:
    """ファイルのMIMEタイプまたは拡張子から適切なパーサーを選択して解析する。"""
    parser_cls = MIME_REGISTRY.get(content_type.split(";")[0].strip())

    if parser_cls is None:
        ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        parser_cls = EXTENSION_REGISTRY.get(ext)

    if parser_cls is None:
        raise UnsupportedFormatError(
            f"Unsupported file format: '{filename}' (content-type: {content_type})"
        )

    # 画像パーサーには max_side を渡す
    if parser_cls is ImageParser:
        return ImageParser(max_side=vision_max_image_side).parse(data)
    return parser_cls().parse(data)

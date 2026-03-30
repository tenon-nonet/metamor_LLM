import io

from app.parsers.base import BaseParser, ParseResult, UnsupportedFormatError


class ImageParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        try:
            from PIL import Image
            import pytesseract
        except ImportError:
            raise UnsupportedFormatError(
                "Image parsing requires Pillow and pytesseract. "
                "Install Tesseract OCR and run: uv add pillow pytesseract"
            )

        from app.core.config import settings
        if settings.tesseract_cmd != "tesseract":
            pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd

        image = Image.open(io.BytesIO(data))
        try:
            text = pytesseract.image_to_string(image, lang="eng+jpn")
        except pytesseract.TesseractNotFoundError:
            raise UnsupportedFormatError(
                "画像のOCRにはTesseract OCRのインストールが必要です。"
                " https://github.com/UB-Mannheim/tesseract/wiki からインストールしてください。"
                " インストール後、.env の TESSERACT_CMD にパスを設定してください。"
            )

        return ParseResult(
            text=text,
            metadata={"width": image.width, "height": image.height, "format": image.format},
        )

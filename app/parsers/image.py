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
        text = pytesseract.image_to_string(image, lang="eng+jpn")

        return ParseResult(
            text=text,
            metadata={"width": image.width, "height": image.height, "format": image.format},
        )

import io

from app.parsers.base import BaseParser, ParseResult, UnsupportedFormatError


class ImageParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        try:
            from PIL import Image
        except ImportError:
            raise UnsupportedFormatError(
                "画像の読み込みには Pillow が必要です: uv add pillow"
            )

        image = Image.open(io.BytesIO(data))
        return ParseResult(
            text="",  # テキスト抽出は Vision LLM が担当
            metadata={"width": image.width, "height": image.height, "format": image.format},
            render_mode="vision",
            structured={"image_bytes": data},
        )

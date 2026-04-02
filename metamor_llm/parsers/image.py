import io

from PIL import Image

from metamor_llm.parsers.base import BaseParser, ParseResult, UnsupportedFormatError

_JPEG_QUALITY = 85


class ImageParser(BaseParser):
    def __init__(self, max_side: int = 1500):
        self.max_side = max_side

    def parse(self, data: bytes) -> ParseResult:
        try:
            image = Image.open(io.BytesIO(data))
        except Exception as e:
            raise UnsupportedFormatError(f"画像ファイルを開けませんでした: {e}")

        meta = {"width": image.width, "height": image.height, "format": image.format}

        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        w, h = image.size
        if max(w, h) > self.max_side:
            scale = self.max_side / max(w, h)
            image = image.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=_JPEG_QUALITY, optimize=True)

        return ParseResult(
            text="",
            metadata=meta,
            render_mode="vision",
            structured={"image_bytes": buf.getvalue(), "mime": "image/jpeg"},
        )

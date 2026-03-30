import io

from PIL import Image

from app.parsers.base import BaseParser, ParseResult, UnsupportedFormatError

_MAX_SIDE = 1500
_JPEG_QUALITY = 85


class ImageParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        try:
            image = Image.open(io.BytesIO(data))
        except Exception as e:
            raise UnsupportedFormatError(f"画像ファイルを開けませんでした: {e}")

        meta = {"width": image.width, "height": image.height, "format": image.format}

        # Vision LLM送信用に最適化（リサイズ + JPEG圧縮）— PIL decode は1回のみ
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")
        w, h = image.size
        if max(w, h) > _MAX_SIDE:
            scale = _MAX_SIDE / max(w, h)
            image = image.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
        buf = io.BytesIO()
        image.save(buf, format="JPEG", quality=_JPEG_QUALITY, optimize=True)

        return ParseResult(
            text="",
            metadata=meta,
            render_mode="vision",
            structured={"image_bytes": buf.getvalue(), "mime": "image/jpeg"},
        )

import io

from pptx import Presentation

from metamor_llm.parsers.base import BaseParser, ParseResult


class PptxParser(BaseParser):
    def parse(self, data: bytes) -> ParseResult:
        prs = Presentation(io.BytesIO(data))
        slide_texts = []

        for i, slide in enumerate(prs.slides, 1):
            texts = []
            for shape in slide.shapes:
                if hasattr(shape, "text") and shape.text.strip():
                    texts.append(shape.text.strip())
            if texts:
                slide_texts.append(f"[Slide {i}]\n" + "\n".join(texts))

        return ParseResult(
            text="\n\n".join(slide_texts),
            metadata={"slides": len(prs.slides)},
        )

import asyncio
import base64
import json
import re
from functools import partial

from langchain_core.messages import HumanMessage, SystemMessage

from app.api.schemas import DocumentAnalysis, SpreadsheetResult, SpreadsheetSheet
from app.core.config import settings
from app.core.llm import get_chat_llm, get_vision_llm
from app.parsers import parse_document

DOCUMENT_SYSTEM_PROMPT = """You are a business document analyzer. Extract the complete structure and content of the document — preserve tables, sections, and all field values.

Return ONLY a valid JSON object. No markdown, no explanation, no code fences.

Required structure:
{
  "title": "Document title inferred from content",
  "sections": [
    {
      "type": "fields",
      "label": "Section heading or null",
      "items": [
        {
          "name": "snake_case_key",
          "label": "Human readable label",
          "type": "text|number|email|date|textarea|phone",
          "value": "extracted value or null",
          "required": false
        }
      ]
    },
    {
      "type": "table",
      "label": "Table heading or null",
      "headers": ["Column 1", "Column 2", "Column 3"],
      "rows": [
        ["row1col1", "row1col2", "row1col3"],
        ["row2col1", "row2col2", "row2col3"]
      ]
    },
    {
      "type": "text",
      "label": "Section heading or null",
      "content": "Free text content that doesn't fit as fields or table"
    }
  ]
}

Rules:
- Preserve ALL tables found in the document as "table" sections with full rows
- Extract ALL key-value pairs as "fields" sections
- Use "textarea" type for multi-line text fields
- Dates must be YYYY-MM-DD format in values
- "name" must be unique snake_case (letters, digits, underscores, starts with letter)
- If the document has multiple logical sections, create multiple section entries
- Output only the raw JSON object, nothing else"""

VISION_PROMPT = """You are a business document digitizer. Analyze this document image and extract its complete structure, layout, and all text content.

Return ONLY a valid JSON object. No markdown, no explanation, no code fences.

Required structure:
{
  "title": "Document title visible in the image",
  "sections": [
    {
      "type": "fields",
      "label": "Section heading or null",
      "items": [
        {
          "name": "snake_case_key",
          "label": "Human readable label",
          "type": "text|number|email|date|textarea|phone",
          "value": "text extracted from the image or null",
          "required": false
        }
      ]
    },
    {
      "type": "table",
      "label": "Table heading or null",
      "headers": ["Column 1", "Column 2"],
      "rows": [
        ["row1col1", "row1col2"],
        ["row2col1", "row2col2"]
      ]
    },
    {
      "type": "text",
      "label": null,
      "content": "Free text blocks"
    }
  ]
}

Rules:
- Read ALL text visible in the image including handwriting
- Preserve table structures as "table" sections
- Extract form fields and their filled values
- Dates must be YYYY-MM-DD format
- "name" must be unique snake_case
- Output only the raw JSON object, nothing else"""


def _optimize_image(data: bytes) -> tuple[bytes, str]:
    """画像をリサイズ・JPEG圧縮してVision LLMへの入力を最適化する"""
    from PIL import Image
    import io

    image = Image.open(io.BytesIO(data))

    # RGBA/P など JPEG非対応モードはRGBに変換
    if image.mode not in ("RGB", "L"):
        image = image.convert("RGB")

    # 最長辺が上限を超えていればリサイズ
    max_side = settings.vision_max_image_side
    w, h = image.size
    if max(w, h) > max_side:
        scale = max_side / max(w, h)
        image = image.resize((int(w * scale), int(h * scale)), Image.LANCZOS)

    buf = io.BytesIO()
    image.save(buf, format="JPEG", quality=85, optimize=True)
    return buf.getvalue(), "image/jpeg"


def _parse_llm_json(raw: str) -> dict:
    raw = re.sub(r"^```(?:json)?\s*", "", raw.strip())
    raw = re.sub(r"\s*```$", "", raw.strip())
    return json.loads(raw)


class IntakeService:
    async def analyze(
        self, filename: str, content_type: str, data: bytes
    ) -> SpreadsheetResult | DocumentAnalysis:
        loop = asyncio.get_event_loop()
        parse_fn = partial(parse_document, filename, content_type, data)
        result = await loop.run_in_executor(None, parse_fn)

        # スプレッドシート: LLM不要
        if result.render_mode == "spreadsheet" and result.structured:
            sheets = [
                SpreadsheetSheet(name=s["name"], rows=s["rows"])
                for s in result.structured["sheets"]
            ]
            return SpreadsheetResult(filename=filename, sheets=sheets)

        # 画像: Vision LLM で一括処理
        if result.render_mode == "vision" and result.structured:
            return await self._analyze_with_vision(
                image_bytes=result.structured["image_bytes"],
                content_type=content_type,
            )

        # テキスト/ドキュメント: テキスト抽出 → LLM
        text = result.text[: settings.intake_max_text_chars]
        llm = get_chat_llm()
        messages = [
            SystemMessage(content=DOCUMENT_SYSTEM_PROMPT),
            HumanMessage(content=f"Document content:\n\n{text}"),
        ]
        response = await llm.ainvoke(messages)
        return DocumentAnalysis.model_validate(_parse_llm_json(response.content))

    async def _analyze_with_vision(
        self, image_bytes: bytes, content_type: str
    ) -> DocumentAnalysis:
        # 画像を最適化してからVision LLMに送る（速度改善）
        optimized, mime = _optimize_image(image_bytes)
        b64 = base64.b64encode(optimized).decode()

        llm = get_vision_llm()
        llm.temperature = 0.1  # 低くすることで出力が安定・高速化
        message = HumanMessage(content=[
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime};base64,{b64}"},
            },
            {
                "type": "text",
                "text": VISION_PROMPT,
            },
        ])
        response = await llm.ainvoke([message])
        return DocumentAnalysis.model_validate(_parse_llm_json(response.content))

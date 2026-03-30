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
        mime = content_type if content_type.startswith("image/") else "image/jpeg"
        b64 = base64.b64encode(image_bytes).decode()

        llm = get_vision_llm()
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

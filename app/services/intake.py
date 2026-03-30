import asyncio
import base64
import json
import re
from functools import partial

from langchain_core.messages import HumanMessage, SystemMessage

from app.api.schemas import (
    DocumentAnalysis, DocumentField, DocumentSection,
    DocumentTemplate, SpreadsheetResult, SpreadsheetSheet,
)
from app.core.llm import get_chat_llm, get_vision_llm
from app.core.config import settings
from app.parsers import parse_document

# 両プロンプトで共有するJSONスキーマ定義
_SCHEMA_TEMPLATE = """\
{
  "title": "string",
  "sections": [
    {
      "type": "fields",
      "label": "string or null",
      "items": [
        {"name": "snake_case_key", "label": "Human readable label",
         "type": "text|number|email|date|textarea|phone",
         "value": "extracted value or null", "required": false}
      ]
    },
    {
      "type": "table",
      "label": "string or null",
      "headers": ["Column 1", "Column 2"],
      "rows": [["row1col1", "row1col2"], ["row2col1", "row2col2"]]
    },
    {
      "type": "text",
      "label": null,
      "content": "Free text content"
    }
  ]
}"""

_COMMON_RULES = """\
- Preserve ALL tables as "table" sections with full rows
- Extract ALL key-value pairs as "fields" sections
- Use "textarea" for multi-line text fields
- Dates must be YYYY-MM-DD format
- "name" must be unique snake_case (letters, digits, underscores, starts with letter)
- Output only the raw JSON object, nothing else"""

DOCUMENT_SYSTEM_PROMPT = f"""You are a business document analyzer. Extract the complete structure and content of the document.

Return ONLY a valid JSON object. No markdown, no explanation, no code fences.

Required structure:
{_SCHEMA_TEMPLATE}

Rules:
{_COMMON_RULES}
- If the document has multiple logical sections, create multiple section entries"""

VISION_PROMPT = f"""You are a business document digitizer. Analyze this document image and extract its complete structure, layout, and all text content including handwriting.

Return ONLY a valid JSON object. No markdown, no explanation, no code fences.

Required structure:
{_SCHEMA_TEMPLATE}

Rules:
{_COMMON_RULES}
- Read ALL text visible in the image including handwriting
- Extract form fields and their filled values"""


def _parse_llm_json(raw: str) -> dict:
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    return json.loads(raw)


def _build_field_list(template: DocumentTemplate) -> str:
    """テンプレートからフィールド一覧文字列を生成（値抽出プロンプト用）。"""
    lines = []
    for s in template.sections:
        if s.type == "fields":
            for f in s.items:
                lines.append(f"  {f['name']} ({f['type']}): {f['label']}")
        elif s.type == "table" and s.headers:
            lines.append(f"  [table] {s.label or 'table'}: {', '.join(s.headers)}")
    return "\n".join(lines)


def _apply_extracted_values(template: DocumentTemplate, values: dict) -> DocumentAnalysis:
    """抽出した値をテンプレート構造に当てはめて DocumentAnalysis を生成する。"""
    sections = []
    for s in template.sections:
        if s.type == "fields":
            items = [
                DocumentField(
                    name=f["name"],
                    label=f["label"],
                    type=f["type"],
                    required=f["required"],
                    value=values.get(f["name"]),
                )
                for f in s.items
            ]
            sections.append(DocumentSection(type="fields", label=s.label, items=items))
        elif s.type == "table":
            # テーブルの行値は辞書から {table_label: [[row], ...]} 形式で取得
            key = s.label or "table"
            raw_rows = values.get(key, [])
            rows = raw_rows if isinstance(raw_rows, list) else []
            sections.append(DocumentSection(type="table", label=s.label, headers=s.headers, rows=rows))
        elif s.type == "text":
            sections.append(DocumentSection(type="text", label=s.label, content=""))
    return DocumentAnalysis(title=template.title, sections=sections)


async def analyze(
    filename: str, content_type: str, data: bytes,
    template: DocumentTemplate | None = None,
) -> SpreadsheetResult | DocumentAnalysis:
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(None, partial(parse_document, filename, content_type, data))

    if result.render_mode == "spreadsheet" and result.structured:
        sheets = [
            SpreadsheetSheet(name=s["name"], rows=s["rows"])
            for s in result.structured["sheets"]
        ]
        return SpreadsheetResult(filename=filename, sheets=sheets)

    if result.render_mode == "vision" and result.structured:
        return await _analyze_with_vision(
            image_bytes=result.structured["image_bytes"],
            mime=result.structured["mime"],
            template=template,
        )

    text = result.text[: settings.intake_max_text_chars]

    if template:
        return await _extract_values_with_template(text=text, template=template)

    llm = get_chat_llm()
    response = await llm.ainvoke([
        SystemMessage(content=DOCUMENT_SYSTEM_PROMPT),
        HumanMessage(content=f"Document content:\n\n{text}"),
    ])
    return DocumentAnalysis.model_validate(_parse_llm_json(response.content))


async def _analyze_with_vision(
    image_bytes: bytes, mime: str, template: DocumentTemplate | None = None
) -> DocumentAnalysis:
    b64 = base64.b64encode(image_bytes).decode()
    llm = get_vision_llm()

    if template:
        field_list = _build_field_list(template)
        prompt = f"""Extract values for the following form fields from this document image.

Fields (name: label):
{field_list}

Return ONLY a JSON object: {{"field_name": "value_or_null", ...}}
For tables, use the table label as key and return rows as list of lists."""
        response = await llm.ainvoke([
            HumanMessage(content=[
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                {"type": "text", "text": prompt},
            ])
        ])
        return _apply_extracted_values(template, _parse_llm_json(response.content))

    response = await llm.ainvoke([
        HumanMessage(content=[
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            {"type": "text", "text": VISION_PROMPT},
        ])
    ])
    return DocumentAnalysis.model_validate(_parse_llm_json(response.content))


async def _extract_values_with_template(text: str, template: DocumentTemplate) -> DocumentAnalysis:
    """テンプレートのフィールド定義を使い、テキストから値のみを抽出する（高速・高精度）。"""
    field_list = _build_field_list(template)
    system = (
        "You are a data extraction assistant. "
        "Extract values for the given form fields from the document. "
        "Return ONLY a valid JSON object, nothing else."
    )
    user = f"""Form fields to fill (name: label):
{field_list}

Document content:
{text}

Return ONLY a JSON object: {{"field_name": "value_or_null", ...}}
For tables, use the table label as key and return rows as list of lists."""

    llm = get_chat_llm(temperature=0.1)
    response = await llm.ainvoke([
        SystemMessage(content=system),
        HumanMessage(content=user),
    ])
    return _apply_extracted_values(template, _parse_llm_json(response.content))

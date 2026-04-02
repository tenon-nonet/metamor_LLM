"""ドキュメント解析コアロジック。FastAPI 非依存。"""

import asyncio
import base64
import json
import logging
import re
from functools import partial

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

from metamor_llm.config import IntakeConfig
from metamor_llm.models import (
    DocumentAnalysis, DocumentField, DocumentSection,
    DocumentTemplate, SpreadsheetResult, SpreadsheetSheet,
)
from metamor_llm.parsers import UnsupportedFormatError, parse_document

logger = logging.getLogger(__name__)

# ===== プロンプトテンプレート =====

# JSON スキーマは Ollama の format="json" モードと組み合わせて使う
# format="json" により余分なマークダウンフェンス・説明文が生成されない
_SCHEMA_COMPACT = '{"title":"str","sections":[{"type":"fields","label":"str|null","items":[{"name":"snake_key","label":"str","type":"text|number|email|date|textarea|phone","value":"str|null","required":false}]},{"type":"table","label":"str|null","headers":["col1"],"rows":[["v1"]]},{"type":"text","label":"str|null","content":"str"}]}'

_COMMON_RULES = "tables→table sections(full rows); key-value→fields sections; multi-line→textarea; dates→YYYY-MM-DD; name=unique snake_case"

DOCUMENT_SYSTEM_PROMPT = (
    "Business document analyzer. Extract complete structure and all content.\n"
    f"Output JSON only. Schema: {_SCHEMA_COMPACT}\n"
    f"Rules: {_COMMON_RULES}; multiple logical sections → multiple entries."
)

VISION_PROMPT = (
    "Business document digitizer. Extract all text (including handwriting), form fields, tables.\n"
    f"Output JSON only. Schema: {_SCHEMA_COMPACT}\n"
    f"Rules: {_COMMON_RULES}; read ALL visible text."
)


# ===== ユーティリティ =====

def _truncate_text(text: str, max_chars: int) -> str:
    """先頭70%＋末尾30%のサンプリングでテキストを切り詰める。"""
    if len(text) <= max_chars:
        return text
    head = int(max_chars * 0.7)
    tail = max_chars - head
    omitted = len(text) - max_chars
    return text[:head] + f"\n\n[... {omitted:,} 文字省略 ...]\n\n" + text[-tail:]


def _parse_llm_json(raw: str) -> dict:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as exc:
        logger.error("LLM が不正な JSON を返しました: %s\n--- raw ---\n%s", exc, raw[:500])
        raise


async def _invoke_with_retry(llm: ChatOllama, messages: list, cfg: IntakeConfig):
    delay = cfg.retry_delay
    last_exc: Exception | None = None
    for attempt in range(1, cfg.retry_attempts + 1):
        try:
            return await llm.ainvoke(messages)
        except Exception as exc:
            last_exc = exc
            logger.warning("LLM 呼び出し失敗 (試行 %d/%d): %s", attempt, cfg.retry_attempts, exc)
            if attempt < cfg.retry_attempts:
                await asyncio.sleep(delay)
                delay *= 2
    raise last_exc


def _make_llm(url: str, model: str, temperature: float, cfg: IntakeConfig) -> ChatOllama:
    """ChatOllama インスタンスを生成する。format="json" で JSON 出力を強制。"""
    return ChatOllama(
        base_url=url,
        model=model,
        temperature=temperature,
        format="json",
        num_predict=cfg.num_predict,
        num_ctx=cfg.num_ctx,
        keep_alive=cfg.keep_alive,
    )


def _build_field_list(template: DocumentTemplate) -> str:
    lines = []
    for s in template.sections:
        if s.type == "fields":
            for f in s.items:
                lines.append(f"  {f['name']} ({f['type']}): {f['label']}")
        elif s.type == "table" and s.headers:
            lines.append(f"  [table] {s.label or 'table'}: {', '.join(s.headers)}")
    return "\n".join(lines)


def _apply_extracted_values(template: DocumentTemplate, values: dict) -> DocumentAnalysis:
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
            key = s.label or "table"
            raw_rows = values.get(key, [])
            rows = raw_rows if isinstance(raw_rows, list) else []
            sections.append(DocumentSection(type="table", label=s.label, headers=s.headers, rows=rows))
        elif s.type == "text":
            sections.append(DocumentSection(type="text", label=s.label, content=values.get(s.label or "", None)))
    return DocumentAnalysis(title=template.title, sections=sections)


# ===== コア解析関数 =====

async def analyze(
    filename: str,
    content_type: str,
    data: bytes,
    cfg: IntakeConfig,
    template: DocumentTemplate | None = None,
) -> SpreadsheetResult | DocumentAnalysis:
    """ファイルを解析してフォーム構造を返す。"""
    loop = asyncio.get_running_loop()
    result = await loop.run_in_executor(
        None,
        partial(parse_document, filename, content_type, data, cfg.vision_max_image_side),
    )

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
            cfg=cfg,
            template=template,
        )

    text = _truncate_text(result.text, cfg.max_text_chars)

    if template:
        return await _extract_values_with_template(text=text, template=template, cfg=cfg)

    logger.info("LLM でテキスト書類を解析中: %s", filename)
    llm = _make_llm(cfg.ollama_url, cfg.model, cfg.llm_temperature, cfg)
    response = await _invoke_with_retry(llm, [
        SystemMessage(content=DOCUMENT_SYSTEM_PROMPT),
        HumanMessage(content=f"Document content:\n\n{text}"),
    ], cfg)
    return DocumentAnalysis.model_validate(_parse_llm_json(response.content))


async def _analyze_with_vision(
    image_bytes: bytes,
    mime: str,
    cfg: IntakeConfig,
    template: DocumentTemplate | None = None,
) -> DocumentAnalysis:
    b64 = base64.b64encode(image_bytes).decode()
    llm = _make_llm(cfg.ollama_url, cfg.vision_model, cfg.template_temperature, cfg)

    if template:
        field_list = _build_field_list(template)
        prompt = (
            f"Extract values for the following form fields from this document image.\n\n"
            f"Fields (name: label):\n{field_list}\n\n"
            f"Return ONLY a JSON object: {{\"field_name\": \"value_or_null\", ...}}\n"
            f"For tables, use the table label as key and return rows as list of lists."
        )
        response = await _invoke_with_retry(llm, [
            HumanMessage(content=[
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                {"type": "text", "text": prompt},
            ])
        ], cfg)
        return _apply_extracted_values(template, _parse_llm_json(response.content))

    logger.info("Vision LLM で画像を解析中")
    response = await _invoke_with_retry(llm, [
        HumanMessage(content=[
            {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            {"type": "text", "text": VISION_PROMPT},
        ])
    ], cfg)
    return DocumentAnalysis.model_validate(_parse_llm_json(response.content))


async def _extract_values_with_template(
    text: str,
    template: DocumentTemplate,
    cfg: IntakeConfig,
) -> DocumentAnalysis:
    field_list = _build_field_list(template)
    system = (
        "You are a data extraction assistant. "
        "Extract values for the given form fields from the document. "
        "Return ONLY a valid JSON object, nothing else."
    )
    user = (
        f"Form fields to fill (name: label):\n{field_list}\n\n"
        f"Document content:\n{text}\n\n"
        f"Return ONLY a JSON object: {{\"field_name\": \"value_or_null\", ...}}\n"
        f"For tables, use the table label as key and return rows as list of lists."
    )
    logger.info("テンプレート「%s」で値を抽出中", template.name)
    llm = _make_llm(cfg.ollama_url, cfg.model, cfg.template_temperature, cfg)
    response = await _invoke_with_retry(llm, [
        SystemMessage(content=system),
        HumanMessage(content=user),
    ], cfg)
    return _apply_extracted_values(template, _parse_llm_json(response.content))

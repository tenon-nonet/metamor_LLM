import asyncio
import json
import re
from functools import partial

from langchain_core.messages import HumanMessage, SystemMessage

from app.api.schemas import FormSchema
from app.core.config import settings
from app.core.llm import get_chat_llm
from app.parsers import parse_document

SYSTEM_PROMPT = """You are a business document analyzer. Analyze the provided document text, extract all input fields a user would need to fill in, and also extract the actual values already present in the document.

Return ONLY a valid JSON object — no markdown, no explanation, no code fences. The JSON must match this exact structure:

{
  "form_title": "string",
  "form_description": "string",
  "fields": [
    {
      "name": "snake_case_key",
      "label": "Human Readable Label",
      "type": "text|number|email|date|select|textarea|checkbox|phone",
      "required": true,
      "placeholder": "string or null",
      "options": [],
      "validation": {
        "min_length": null,
        "max_length": null,
        "min": null,
        "max": null,
        "pattern": null
      },
      "section": "string or null"
    }
  ],
  "extracted_values": {
    "snake_case_key": "value extracted from the document or null if not found"
  }
}

Rules:
- "name" must be unique, snake_case, letters/digits/underscores only, starting with a letter
- "options" is non-empty only when "type" is "select"
- "section" groups related fields under a heading (use null if no grouping needed)
- Infer field types intelligently (e.g., date fields → "date", email fields → "email")
- Do not include fields that are purely informational labels with no user input
- "extracted_values" must have a key for every field in "fields"
- For "extracted_values", use null if the value is not found in the document
- For "checkbox" type, use true or false in "extracted_values"
- Dates in "extracted_values" must be in YYYY-MM-DD format
- Output only the raw JSON object, nothing else"""


class IntakeService:
    async def analyze(self, filename: str, content_type: str, data: bytes) -> FormSchema:
        loop = asyncio.get_event_loop()
        parse_fn = partial(parse_document, filename, content_type, data)
        result = await loop.run_in_executor(None, parse_fn)

        text = result.text[: settings.intake_max_text_chars]

        llm = get_chat_llm()
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=f"Document content:\n\n{text}"),
        ]

        response = await llm.ainvoke(messages)
        raw = response.content

        raw = re.sub(r"^```(?:json)?\s*", "", raw.strip())
        raw = re.sub(r"\s*```$", "", raw.strip())

        schema_dict = json.loads(raw)
        return FormSchema.model_validate(schema_dict)

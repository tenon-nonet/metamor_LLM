"""テンプレートのDB保存・管理サービス。"""

import json
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import delete, select

from app.db import AsyncSessionLocal, TemplateRow
from metamor_llm.models import DocumentAnalysis, DocumentTemplate, TemplateSection

logger = logging.getLogger(__name__)


def _to_template_sections(analysis: DocumentAnalysis) -> list[dict]:
    sections = []
    for s in analysis.sections:
        if s.type == "fields":
            items = [
                {"name": f.name, "label": f.label, "type": f.type, "required": f.required}
                for f in s.items
            ]
            sections.append({"type": "fields", "label": s.label, "items": items, "headers": []})
        elif s.type == "table":
            sections.append({"type": "table", "label": s.label, "items": [], "headers": s.headers})
        elif s.type == "text":
            sections.append({"type": "text", "label": s.label, "items": [], "headers": []})
    return sections


def _row_to_model(row: TemplateRow) -> DocumentTemplate:
    sections_data = json.loads(row.sections_json)
    return DocumentTemplate(
        id=row.id,
        name=row.name,
        title=row.title,
        created_at=row.created_at,
        sections=[TemplateSection(**s) for s in sections_data],
    )


async def save(name: str, analysis: DocumentAnalysis) -> DocumentTemplate:
    template_id = str(uuid.uuid4())
    sections = _to_template_sections(analysis)
    async with AsyncSessionLocal() as session:
        row = TemplateRow(
            id=template_id,
            name=name,
            title=analysis.title,
            sections_json=json.dumps(sections, ensure_ascii=False),
            created_at=datetime.now(timezone.utc),
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
    return _row_to_model(row)


async def list_all() -> list[DocumentTemplate]:
    async with AsyncSessionLocal() as session:
        result = await session.execute(
            select(TemplateRow).order_by(TemplateRow.created_at.desc())
        )
        rows = result.scalars().all()
    return [_row_to_model(r) for r in rows]


async def get(template_id: str) -> DocumentTemplate | None:
    async with AsyncSessionLocal() as session:
        row = await session.get(TemplateRow, template_id)
    if row is None:
        return None
    return _row_to_model(row)


async def delete_template(template_id: str) -> bool:
    async with AsyncSessionLocal() as session:
        row = await session.get(TemplateRow, template_id)
        if row is None:
            return False
        await session.delete(row)
        await session.commit()
    return True

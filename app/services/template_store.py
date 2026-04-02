"""ファイルベースのテンプレート保存・管理サービス。
各テンプレートは data/templates/<uuid>.json として保存される。
"""

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.api.schemas import DocumentAnalysis, DocumentTemplate, TemplateSection
from app.core.config import settings

logger = logging.getLogger(__name__)


def _dir() -> Path:
    d = Path(settings.templates_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _to_template_sections(analysis: DocumentAnalysis) -> list[TemplateSection]:
    """DocumentAnalysis からテンプレート用のセクション（値なし）を生成する。"""
    sections = []
    for s in analysis.sections:
        if s.type == "fields":
            items = [
                {"name": f.name, "label": f.label, "type": f.type, "required": f.required}
                for f in s.items
            ]
            sections.append(TemplateSection(type="fields", label=s.label, items=items))
        elif s.type == "table":
            sections.append(TemplateSection(type="table", label=s.label, headers=s.headers))
        elif s.type == "text":
            sections.append(TemplateSection(type="text", label=s.label))
    return sections


def save(name: str, analysis: DocumentAnalysis) -> DocumentTemplate:
    """DocumentAnalysis を値なしのテンプレートとして保存する。"""
    template = DocumentTemplate(
        id=str(uuid.uuid4()),
        name=name,
        created_at=datetime.now(timezone.utc),
        title=analysis.title,
        sections=_to_template_sections(analysis),
    )
    path = _dir() / f"{template.id}.json"
    path.write_text(template.model_dump_json(), encoding="utf-8")
    return template


def list_all() -> list[DocumentTemplate]:
    """保存済みテンプレートを作成日時の降順で返す。"""
    templates = []
    for path in _dir().glob("*.json"):
        try:
            templates.append(DocumentTemplate.model_validate_json(path.read_text(encoding="utf-8")))
        except Exception:
            logger.warning("テンプレートファイルの読み込みに失敗しました: %s", path)
            continue
    return sorted(templates, key=lambda t: t.created_at, reverse=True)


def get(template_id: str) -> DocumentTemplate | None:
    path = _dir() / f"{template_id}.json"
    if not path.exists():
        return None
    try:
        return DocumentTemplate.model_validate_json(path.read_text(encoding="utf-8"))
    except Exception:
        logger.warning("テンプレートファイルの読み込みに失敗しました: %s", path)
        return None


def delete(template_id: str) -> bool:
    path = _dir() / f"{template_id}.json"
    if path.exists():
        path.unlink()
        return True
    return False

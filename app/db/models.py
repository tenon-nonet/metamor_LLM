"""SQLAlchemy ORM モデル定義。"""

import json
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.engine import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class TemplateRow(Base):
    __tablename__ = "templates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    sections_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    def sections(self) -> list[dict]:
        return json.loads(self.sections_json)


class HistoryRow(Base):
    __tablename__ = "history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    render_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    data_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    tables_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "title": self.title,
            "render_mode": self.render_mode,
            "data": json.loads(self.data_json),
            "tables": json.loads(self.tables_json),
            "submitted_at": self.submitted_at.isoformat(),
        }


class CacheRow(Base):
    __tablename__ = "analysis_cache"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    result_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, nullable=False
    )

"""提出履歴のDB保存・管理サービス。"""

import json
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, or_

from app.db import AsyncSessionLocal, HistoryRow
from app.api.schemas import StructuredOutput

logger = logging.getLogger(__name__)


async def save(output: StructuredOutput) -> str:
    """StructuredOutput を履歴として保存し、割り当てた ID を返す。"""
    record_id = str(uuid.uuid4())
    async with AsyncSessionLocal() as session:
        row = HistoryRow(
            id=record_id,
            title=output.title,
            render_mode=output.render_mode,
            data_json=json.dumps(output.data, ensure_ascii=False),
            tables_json=json.dumps(output.tables, ensure_ascii=False),
            submitted_at=output.submitted_at if isinstance(output.submitted_at, datetime)
                         else datetime.now(timezone.utc),
        )
        session.add(row)
        await session.commit()
    logger.info("提出履歴を保存しました: %s", record_id)
    return record_id


async def list_all(q: str | None = None) -> list[dict]:
    """保存済み履歴を提出日時の降順で返す。q が指定された場合はタイトルで絞り込む。"""
    async with AsyncSessionLocal() as session:
        stmt = select(HistoryRow).order_by(HistoryRow.submitted_at.desc())
        if q:
            stmt = stmt.where(HistoryRow.title.ilike(f"%{q}%"))
        result = await session.execute(stmt)
        rows = result.scalars().all()
    return [r.to_dict() for r in rows]


async def get(record_id: str) -> dict | None:
    """ID で履歴を1件取得する。存在しない場合は None を返す。"""
    async with AsyncSessionLocal() as session:
        row = await session.get(HistoryRow, record_id)
    if row is None:
        return None
    return row.to_dict()


async def delete(record_id: str) -> bool:
    async with AsyncSessionLocal() as session:
        row = await session.get(HistoryRow, record_id)
        if row is None:
            return False
        await session.delete(row)
        await session.commit()
    return True

"""LLM解析結果のDBキャッシュ。SHA-256ハッシュをキーとして保存。"""

import json
import logging
from datetime import datetime, timezone, timedelta

from sqlalchemy import delete, select

from app.db import AsyncSessionLocal, CacheRow
from app.core.config import settings
from metamor_llm.models import IntakeResult

logger = logging.getLogger(__name__)


async def get(key: str) -> dict | None:
    """キャッシュから解析結果を取得する。TTL切れの場合は None を返す。"""
    async with AsyncSessionLocal() as session:
        row = await session.get(CacheRow, key)

    if row is None:
        return None

    # TTL チェック
    if settings.cache_ttl_hours > 0:
        age = datetime.now(timezone.utc) - row.created_at.replace(tzinfo=timezone.utc)
        if age > timedelta(hours=settings.cache_ttl_hours):
            await delete_cache(key)
            logger.debug("キャッシュ期限切れ: %s", key[:16])
            return None

    try:
        return json.loads(row.result_json)
    except Exception:
        return None


async def save(key: str, result: IntakeResult) -> None:
    """解析結果をキャッシュに保存する。"""
    result_json = json.dumps(result.model_dump(mode="json"), ensure_ascii=False)
    async with AsyncSessionLocal() as session:
        # upsert: 既存キーは更新
        existing = await session.get(CacheRow, key)
        if existing:
            existing.result_json = result_json
            existing.created_at = datetime.now(timezone.utc)
        else:
            session.add(CacheRow(
                key=key,
                result_json=result_json,
                created_at=datetime.now(timezone.utc),
            ))
        await session.commit()
    logger.debug("キャッシュ保存: %s", key[:16])


async def delete_cache(key: str) -> None:
    async with AsyncSessionLocal() as session:
        row = await session.get(CacheRow, key)
        if row:
            await session.delete(row)
            await session.commit()


async def clear_all() -> int:
    """全キャッシュを削除して削除件数を返す。"""
    async with AsyncSessionLocal() as session:
        result = await session.execute(delete(CacheRow))
        await session.commit()
        return result.rowcount

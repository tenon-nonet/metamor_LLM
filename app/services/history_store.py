"""提出履歴のファイルベース保存・管理サービス。
各提出結果は data/history/<uuid>.json として保存される。
"""

import json
import logging
import uuid
from pathlib import Path

from app.api.schemas import StructuredOutput
from app.core.config import settings

logger = logging.getLogger(__name__)


def _dir() -> Path:
    d = Path(settings.history_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def save(output: StructuredOutput) -> str:
    """StructuredOutput を履歴として保存し、割り当てた ID を返す。"""
    record_id = str(uuid.uuid4())
    data = output.model_dump(mode="json")
    data["id"] = record_id
    path = _dir() / f"{record_id}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("提出履歴を保存しました: %s", record_id)
    return record_id


def list_all() -> list[dict]:
    """保存済み履歴を提出日時の降順で返す。"""
    records = []
    for path in _dir().glob("*.json"):
        try:
            records.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            logger.warning("履歴ファイルの読み込みに失敗しました: %s", path)
    return sorted(records, key=lambda r: r.get("submitted_at", ""), reverse=True)


def get(record_id: str) -> dict | None:
    """ID で履歴を1件取得する。存在しない場合は None を返す。"""
    path = _dir() / f"{record_id}.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        logger.warning("履歴ファイルの読み込みに失敗しました: %s", path)
        return None


def delete(record_id: str) -> bool:
    path = _dir() / f"{record_id}.json"
    if path.exists():
        path.unlink()
        return True
    return False

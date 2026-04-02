"""FastAPI アプリ用の intake サービス。
コアロジックは metamor_llm.intake に委譲する。
"""

import logging

from metamor_llm.intake import analyze as _core_analyze
from metamor_llm.models import DocumentTemplate, IntakeResult

from app.core.config import settings

logger = logging.getLogger(__name__)


async def analyze(
    filename: str,
    content_type: str,
    data: bytes,
    template: DocumentTemplate | None = None,
) -> IntakeResult:
    """ファイルを解析してフォーム構造を返す。アプリ設定を自動適用する。"""
    cfg = settings.to_intake_config()
    return await _core_analyze(
        filename=filename,
        content_type=content_type,
        data=data,
        cfg=cfg,
        template=template,
    )

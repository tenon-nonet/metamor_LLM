"""処理完了後に外部URLへ結果を送信するWebhookサービス。"""

import asyncio
import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

_RETRY_ATTEMPTS = 3
_RETRY_DELAY = 2.0


async def send(payload: dict) -> None:
    """Webhook URLに payload を POST する。設定がない場合は何もしない。"""
    url = settings.webhook_url
    if not url:
        return

    headers = {"Content-Type": "application/json"}
    if settings.webhook_secret:
        headers["X-Webhook-Secret"] = settings.webhook_secret

    delay = _RETRY_DELAY
    async with httpx.AsyncClient(timeout=10.0) as client:
        for attempt in range(1, _RETRY_ATTEMPTS + 1):
            try:
                resp = await client.post(url, json=payload, headers=headers)
                resp.raise_for_status()
                logger.info("Webhook 送信成功: %s (status=%d)", url, resp.status_code)
                return
            except Exception as exc:
                logger.warning("Webhook 送信失敗 (試行 %d/%d): %s", attempt, _RETRY_ATTEMPTS, exc)
                if attempt < _RETRY_ATTEMPTS:
                    await asyncio.sleep(delay)
                    delay *= 2
        logger.error("Webhook 送信を %d 回試みましたが失敗しました: %s", _RETRY_ATTEMPTS, url)

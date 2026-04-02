import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.intake_routes import intake_router
from app.api.routes import router
from app.core.config import settings
from app.db import init_db

logger = logging.getLogger(__name__)


async def _warmup_models() -> None:
    """起動時に Ollama モデルをメモリへ事前ロードする。

    /api/generate に空プロンプトを送ることで Ollama がモデルをロードする。
    失敗してもアプリ起動は継続する。
    """
    async def _ping(model: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                await client.post(
                    f"{settings.ollama_base_url}/api/generate",
                    json={"model": model, "prompt": "", "stream": False,
                          "keep_alive": settings.llm_keep_alive},
                )
            logger.info("モデルウォームアップ完了: %s", model)
        except Exception as exc:
            logger.warning("モデルウォームアップ失敗 (%s): %s", model, exc)

    models = list({settings.ollama_model, settings.vision_model})
    await asyncio.gather(*[_ping(m) for m in models])


@asynccontextmanager
async def lifespan(app: FastAPI):
    # データディレクトリ作成
    Path(settings.upload_dir).mkdir(parents=True, exist_ok=True)
    Path("data").mkdir(exist_ok=True)
    # DB テーブル初期化
    await init_db()
    # Ollama モデルをバックグラウンドでウォームアップ
    asyncio.create_task(_warmup_models())
    yield


app = FastAPI(
    title=settings.app_name,
    description="Local LLM core engine — REST API powered by Ollama",
    version="0.2.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory="app/static"), name="static")

app.include_router(router, prefix="/api/v1")
app.include_router(intake_router, prefix="/api/v1")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=settings.debug,
    )

"""DB エンジン・セッション管理。

DATABASE_URL 環境変数で接続先を切り替え可能:
  SQLite  (デフォルト): sqlite+aiosqlite:///data/metamor.db
  PostgreSQL:           postgresql+asyncpg://user:pass@host/db
"""

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings


class Base(DeclarativeBase):
    pass


def _get_engine():
    url = settings.database_url
    connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
    return create_async_engine(
        url,
        connect_args=connect_args,
        echo=settings.debug,
    )


engine = _get_engine()

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncSession:
    """FastAPI Depends 用のセッションジェネレーター。"""
    async with AsyncSessionLocal() as session:
        yield session


async def init_db() -> None:
    """全テーブルを作成する（存在する場合はスキップ）。"""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

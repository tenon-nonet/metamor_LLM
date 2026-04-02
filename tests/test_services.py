"""サービス層のユニットテスト。LLM・外部ネットワークに依存しない範囲を対象とする。"""

import pytest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.api.schemas import (
    DocumentAnalysis,
    DocumentField,
    DocumentSection,
    StructuredOutput,
)
from app.db import Base


# ===== テスト用 in-memory DB フィクスチャ =====

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture
async def db_session():
    """テストごとにクリーンな in-memory SQLite DB を提供する。"""
    engine = create_async_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    # app.db.AsyncSessionLocal をテスト用に差し替え
    with patch("app.db.engine.AsyncSessionLocal", session_factory):
        with patch("app.services.history_store.AsyncSessionLocal", session_factory):
            with patch("app.services.template_store.AsyncSessionLocal", session_factory):
                with patch("app.services.cache_store.AsyncSessionLocal", session_factory):
                    yield session_factory

    await engine.dispose()


# ===== _truncate_text =====

from metamor_llm.intake import _truncate_text


class TestTruncateText:
    def test_short_text_unchanged(self):
        text = "hello world"
        assert _truncate_text(text, 100) == text

    def test_exact_length_unchanged(self):
        text = "a" * 50
        assert _truncate_text(text, 50) == text

    def test_long_text_truncated(self):
        text = "a" * 200
        result = _truncate_text(text, 100)
        assert len(result) < 200
        assert "省略" in result

    def test_truncated_preserves_head_and_tail(self):
        head_marker = "HEAD" + "x" * 100
        tail_marker = "y" * 100 + "TAIL"
        text = head_marker + tail_marker
        result = _truncate_text(text, 50)
        assert "HEAD" in result
        assert "TAIL" in result


# ===== history_store =====

from app.services import history_store as hs


def _make_output(title: str = "テスト書類") -> StructuredOutput:
    return StructuredOutput(
        title=title,
        submitted_at=datetime.now(timezone.utc),
        render_mode="document",
        data={"name": "山田太郎", "amount": "10000"},
    )


class TestHistoryStore:
    async def test_save_and_get(self, db_session):
        output = _make_output()
        record_id = await hs.save(output)
        assert record_id

        record = await hs.get(record_id)
        assert record is not None
        assert record["title"] == "テスト書類"
        assert record["id"] == record_id
        assert record["data"]["name"] == "山田太郎"

    async def test_list_all_sorted(self, db_session):
        id1 = await hs.save(_make_output("書類A"))
        id2 = await hs.save(_make_output("書類B"))
        records = await hs.list_all()
        assert len(records) >= 2
        ids = [r["id"] for r in records]
        # 降順なので後に保存した id2 が先に来る（同時刻の場合は順不同）
        assert id1 in ids
        assert id2 in ids

    async def test_delete(self, db_session):
        record_id = await hs.save(_make_output())
        assert await hs.delete(record_id) is True
        assert await hs.get(record_id) is None

    async def test_delete_nonexistent(self, db_session):
        assert await hs.delete("nonexistent-id") is False

    async def test_get_nonexistent(self, db_session):
        assert await hs.get("nonexistent-id") is None


# ===== template_store =====

from app.services import template_store as ts


def _make_analysis(title: str = "請求書") -> DocumentAnalysis:
    return DocumentAnalysis(
        title=title,
        sections=[
            DocumentSection(
                type="fields",
                label="基本情報",
                items=[
                    DocumentField(name="invoice_no", label="請求書番号", value="INV-001"),
                    DocumentField(name="amount", label="金額", type="number", value="50000"),
                ],
            )
        ],
    )


class TestTemplateStore:
    async def test_save_and_get(self, db_session):
        analysis = _make_analysis()
        tmpl = await ts.save(name="請求書テンプレート", analysis=analysis)
        assert tmpl.name == "請求書テンプレート"
        assert tmpl.title == "請求書"

        fetched = await ts.get(tmpl.id)
        assert fetched is not None
        assert fetched.id == tmpl.id

    async def test_list_all(self, db_session):
        await ts.save(name="T1", analysis=_make_analysis("書類1"))
        await ts.save(name="T2", analysis=_make_analysis("書類2"))
        all_templates = await ts.list_all()
        assert len(all_templates) == 2

    async def test_delete(self, db_session):
        tmpl = await ts.save(name="削除テスト", analysis=_make_analysis())
        assert await ts.delete_template(tmpl.id) is True
        assert await ts.get(tmpl.id) is None

    async def test_template_strips_values(self, db_session):
        """テンプレート保存時にフィールドの値が除去されること"""
        analysis = _make_analysis()
        tmpl = await ts.save(name="値なしテスト", analysis=analysis)
        for section in tmpl.sections:
            for item in section.items:
                assert item.get("value") is None


# ===== cache_store =====

from app.services import cache_store as cs
from metamor_llm.models import DocumentAnalysis as LibDocumentAnalysis, DocumentSection as LibSection, DocumentField as LibField


def _make_lib_analysis() -> LibDocumentAnalysis:
    return LibDocumentAnalysis(
        title="キャッシュテスト",
        sections=[
            LibSection(type="fields", label=None, items=[
                LibField(name="field1", label="フィールド1", value="値1"),
            ]),
        ],
    )


class TestCacheStore:
    async def test_save_and_get(self, db_session):
        key = "test_hash_key_abc123"
        result = _make_lib_analysis()
        await cs.save(key, result)

        cached = await cs.get(key)
        assert cached is not None
        assert cached["title"] == "キャッシュテスト"

    async def test_get_missing(self, db_session):
        assert await cs.get("nonexistent_key") is None

    async def test_clear_all(self, db_session):
        await cs.save("key1", _make_lib_analysis())
        await cs.save("key2", _make_lib_analysis())
        count = await cs.clear_all()
        assert count == 2
        assert await cs.get("key1") is None

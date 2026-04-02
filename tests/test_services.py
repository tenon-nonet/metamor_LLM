"""サービス層のユニットテスト。LLM・ファイルシステムに依存しない範囲を対象とする。"""

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.api.schemas import (
    DocumentAnalysis,
    DocumentField,
    DocumentSection,
    StructuredOutput,
)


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
        # 先頭と末尾の特徴的な文字列が両方残っていること
        head_marker = "HEAD" + "x" * 100
        tail_marker = "y" * 100 + "TAIL"
        text = head_marker + tail_marker
        result = _truncate_text(text, 50)
        assert "HEAD" in result
        assert "TAIL" in result


# ===== history_store =====

from app.services import history_store as hs
from app.core import config


class TestHistoryStore:
    @pytest.fixture(autouse=True)
    def tmp_history_dir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config.settings, "history_dir", str(tmp_path / "history"))

    def _make_output(self, title: str = "テスト書類") -> StructuredOutput:
        return StructuredOutput(
            title=title,
            submitted_at=datetime.now(timezone.utc),
            render_mode="document",
            data={"name": "山田太郎", "amount": "10000"},
        )

    def test_save_and_get(self):
        output = self._make_output()
        record_id = hs.save(output)
        assert record_id

        record = hs.get(record_id)
        assert record is not None
        assert record["title"] == "テスト書類"
        assert record["id"] == record_id
        assert record["data"]["name"] == "山田太郎"

    def test_list_all_sorted(self):
        import time
        id1 = hs.save(self._make_output("書類A"))
        time.sleep(0.01)  # submitted_at の順序を確実にする
        id2 = hs.save(self._make_output("書類B"))
        records = hs.list_all()
        assert len(records) == 2
        # 降順なので新しいものが先
        ids = [r["id"] for r in records]
        assert ids[0] == id2
        assert ids[1] == id1

    def test_delete(self):
        record_id = hs.save(self._make_output())
        assert hs.delete(record_id) is True
        assert hs.get(record_id) is None

    def test_delete_nonexistent(self):
        assert hs.delete("nonexistent-id") is False

    def test_get_nonexistent(self):
        assert hs.get("nonexistent-id") is None


# ===== template_store =====

from app.services import template_store as ts


class TestTemplateStore:
    @pytest.fixture(autouse=True)
    def tmp_templates_dir(self, tmp_path, monkeypatch):
        monkeypatch.setattr(config.settings, "templates_dir", str(tmp_path / "templates"))

    def _make_analysis(self, title: str = "請求書") -> DocumentAnalysis:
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

    def test_save_and_get(self):
        analysis = self._make_analysis()
        tmpl = ts.save(name="請求書テンプレート", analysis=analysis)
        assert tmpl.name == "請求書テンプレート"
        assert tmpl.title == "請求書"

        fetched = ts.get(tmpl.id)
        assert fetched is not None
        assert fetched.id == tmpl.id

    def test_list_all(self):
        ts.save(name="T1", analysis=self._make_analysis("書類1"))
        ts.save(name="T2", analysis=self._make_analysis("書類2"))
        all_templates = ts.list_all()
        assert len(all_templates) == 2

    def test_delete(self):
        tmpl = ts.save(name="削除テスト", analysis=self._make_analysis())
        assert ts.delete(tmpl.id) is True
        assert ts.get(tmpl.id) is None

    def test_template_strips_values(self):
        """テンプレート保存時にフィールドの値が除去されること"""
        analysis = self._make_analysis()
        tmpl = ts.save(name="値なしテスト", analysis=analysis)
        for section in tmpl.sections:
            for item in section.items:
                assert "value" not in item or item.get("value") is None

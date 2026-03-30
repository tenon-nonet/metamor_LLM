# metamor-LLM

ローカルLLMをコアエンジンとしたビジネス汎用書類取り込みシステム。
Ollama + FastAPI + HTMX で動作し、あらゆる形式の書類をアップロードするとフォームが自動生成される。

---

## 必要なもの

| ツール | バージョン | 用途 |
|---|---|---|
| Python | 3.11 以上 | アプリ本体 |
| [uv](https://docs.astral.sh/uv/) | 最新 | パッケージ管理 |
| [Ollama](https://ollama.com/) | 最新 | ローカルLLM実行 |
| [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) | 5.x | 画像・スキャンの文字認識（任意） |

---

## セットアップ

### 1. リポジトリをクローン

```bash
git clone <repository-url>
cd metamor_LLM
```

### 2. 依存パッケージをインストール

```bash
uv sync
```

### 3. Ollama でモデルを取得

```bash
# 推奨: 日本語・構造化出力に強い
ollama pull qwen2.5:7b

# または軽量モデル
ollama pull llama3.2
```

### 4. 環境変数を設定

```bash
cp .env.example .env
```

`.env` を編集して使用するモデル名などを設定する。

```env
OLLAMA_MODEL=qwen2.5:7b   # 取得したモデル名に合わせる
```

---

## 起動

### Ollama を起動（別ターミナル）

```bash
ollama serve
```

### アプリを起動

```bash
# 通常起動
uv run uvicorn app.main:app

# 開発時（ホットリロードあり）
uv run uvicorn app.main:app --reload
```

ブラウザで開く → `http://localhost:8000/api/v1/intake/`

---

## 機能

### 汎用書類取り込み（`feature/document-intake` ブランチ）

| ファイル形式 | 処理方式 | 表示形式 |
|---|---|---|
| Excel (.xlsx) | 直接解析（LLM不使用） | スプレッドシート形式で編集 |
| CSV | 直接解析（LLM不使用） | スプレッドシート形式で編集 |
| PDF | LLM解析 | フィールド + テーブル + テキストセクション |
| Word (.docx) | LLM解析 | フィールド + テーブル + テキストセクション |
| PowerPoint (.pptx) | LLM解析 | フィールド + テキストセクション |
| 画像 (JPG/PNG/TIFF等) | OCR + LLM解析 | フィールド + テキストセクション |
| テキスト (.txt) | LLM解析 | フィールド + テキストセクション |

**動作フロー**

```
ファイルアップロード
  → 形式を自動判定してテキスト/構造を抽出
  → LLMが書類構造を解析（Excel/CSVはスキップ）
  → 書類の形式に合わせたUIを自動生成
  → 抽出した値をフォームに事前入力
  → 人間が内容を確認・修正して送信
  → 構造化JSONとして出力
```

### APIエンドポイント

| メソッド | パス | 概要 |
|---|---|---|
| GET | `/api/v1/health` | 接続確認 |
| POST | `/api/v1/generate` | 汎用テキスト生成 |
| GET | `/api/v1/intake/` | 書類アップロードUI |
| POST | `/api/v1/intake/analyze` | 書類解析・フォーム生成 |
| POST | `/api/v1/intake/submit` | フォーム送信・構造化出力 |

API ドキュメント → `http://localhost:8000/docs`

---

## 設定一覧

| 環境変数 | デフォルト | 説明 |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama サーバーのURL |
| `OLLAMA_MODEL` | `llama3.2` | 使用するモデル名 |
| `API_HOST` | `0.0.0.0` | APIサーバーのホスト |
| `API_PORT` | `8000` | APIサーバーのポート |
| `DEBUG` | `False` | デバッグ・ホットリロード |
| `MAX_UPLOAD_BYTES` | `20971520` | アップロード上限（20MB） |
| `INTAKE_MAX_TEXT_CHARS` | `12000` | LLMに渡すテキストの最大文字数 |
| `TESSERACT_CMD` | `tesseract` | Tesseract の実行ファイルパス |

---

## 精度改善のヒント

```bash
# より高精度なモデルに切り替える
ollama pull qwen2.5:14b

# .env を更新
OLLAMA_MODEL=qwen2.5:14b
```

temperature を下げると JSON 出力が安定する（`app/core/llm.py` で調整可能）。

---

## ブランチ構成

| ブランチ | 内容 |
|---|---|
| `main` | ベース（汎用LLM APIのみ） |
| `develop` | 開発ベース |
| `feature/document-intake` | 汎用書類取り込み機能 |

---

## 開発

```bash
# テスト実行
uv run pytest

# Lint
uv run ruff check app/
```

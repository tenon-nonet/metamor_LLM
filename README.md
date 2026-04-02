# metamor-LLM

ローカルLLMをコアエンジンとしたビジネス汎用書類取り込みシステム。  
あらゆる形式の書類をアップロードすると書類に合わせたフォームが自動生成される。  
FastAPI アプリとして動かすことも、**`metamor_llm` パッケージとして他アプリに組み込む**こともできる。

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
# テキスト解析用（日本語・JSON出力に強い）
ollama pull qwen2.5:7b

# 画像・スキャン解析用（Vision モデル）
ollama pull qwen2.5vl:7b

# または軽量テキストモデル
ollama pull llama3.2
```

### 4. 環境変数を設定

```bash
cp .env.example .env
```

`.env` を編集して使用するモデル名などを設定する。

```env
OLLAMA_MODEL=qwen2.5:7b
VISION_MODEL=qwen2.5vl:7b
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

### 書類アップロード → フォーム自動生成

| ファイル形式 | 処理方式 | 表示形式 |
|---|---|---|
| Excel (.xlsx) | 直接解析（LLM不使用） | スプレッドシート形式で編集 |
| CSV | 直接解析（LLM不使用） | スプレッドシート形式で編集 |
| PDF | LLM解析 | フィールド + テーブル + テキストセクション |
| Word (.docx) | LLM解析 | フィールド + テーブル + テキストセクション |
| PowerPoint (.pptx) | LLM解析 | フィールド + テキストセクション |
| 画像 (JPG/PNG/TIFF等) | Vision LLM解析 | フィールド + テキストセクション |
| テキスト (.txt) | LLM解析 | フィールド + テキストセクション |

**動作フロー**

```
ファイルアップロード
  → SHA-256 ハッシュでキャッシュ確認（ヒット時は即時返却）
  → 形式を自動判定してテキスト/構造を抽出
  → LLM が書類構造を解析（Excel/CSV はスキップ）
  → SSE でリアルタイム進捗を配信（3ステップ表示）
  → 書類の形式に合わせた UI を自動生成
  → 抽出した値をフォームに事前入力
  → 人間が内容を確認・修正して送信
  → 構造化 JSON として保存・出力
```

### その他の機能

- **テンプレート保存** — フォーム構造を保存し、次回同じ書類をより高速・高精度に処理
- **バッチ処理** — 最大10ファイルを一括解析
- **提出履歴** — 送信済みデータを DB に保存・閲覧・削除
- **Webhook** — フォーム送信時に外部 URL へ JSON を POST
- **ダークモード** — トグルボタンで切替、`localStorage` に保存
- **フォームバリデーション** — 必須フィールドの未入力チェック
- **フィールドカスタマイズ** — ドラッグ&ドロップで並び替え、フィールド追加・削除

---

## APIエンドポイント

| メソッド | パス | 概要 |
|---|---|---|
| GET | `/api/v1/health` | 接続確認 |
| GET | `/api/v1/intake/` | 書類アップロード UI |
| POST | `/api/v1/intake/analyze/start` | 解析ジョブ開始（`{job_id}` を返す） |
| GET | `/api/v1/intake/analyze/events/{job_id}` | SSE で進捗・完了 HTML を配信 |
| POST | `/api/v1/intake/submit` | フォーム送信・構造化 JSON 保存 |
| GET | `/api/v1/intake/batch` | バッチ処理 UI |
| POST | `/api/v1/intake/batch` | 複数ファイル一括解析 |
| GET | `/api/v1/intake/history` | 提出履歴一覧 |
| GET | `/api/v1/intake/history/{id}` | 履歴詳細 |
| DELETE | `/api/v1/intake/history/{id}` | 履歴削除 |
| GET | `/api/v1/intake/templates` | テンプレート一覧 |
| POST | `/api/v1/intake/templates` | テンプレート保存 |
| DELETE | `/api/v1/intake/templates/{id}` | テンプレート削除 |

API ドキュメント → `http://localhost:8000/docs`

---

## 設定一覧

| 環境変数 | デフォルト | 説明 |
|---|---|---|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama サーバーの URL |
| `OLLAMA_MODEL` | `llama3.2` | テキスト解析モデル |
| `VISION_MODEL` | `qwen2.5vl:7b` | 画像解析（Vision）モデル |
| `DATABASE_URL` | `sqlite+aiosqlite:///data/metamor.db` | DB 接続 URL（PostgreSQL も可） |
| `CACHE_TTL_HOURS` | `24` | 解析結果キャッシュの有効時間（0 で無期限） |
| `MAX_UPLOAD_BYTES` | `20971520` | アップロード上限（20 MB） |
| `INTAKE_MAX_TEXT_CHARS` | `12000` | LLM に渡すテキストの最大文字数 |
| `LLM_NUM_PREDICT` | `4096` | LLM の最大出力トークン数（-1 で無制限） |
| `LLM_NUM_CTX` | `8192` | LLM のコンテキストウィンドウサイズ |
| `LLM_KEEP_ALIVE` | `10m` | Ollama モデルのメモリ保持時間 |
| `WEBHOOK_URL` | *(未設定)* | フォーム送信時の Webhook 送信先 |
| `WEBHOOK_SECRET` | *(未設定)* | `X-Webhook-Secret` ヘッダー値 |
| `API_HOST` | `0.0.0.0` | API サーバーのホスト |
| `API_PORT` | `8000` | API サーバーのポート |
| `DEBUG` | `False` | デバッグ・ホットリロード |

### PostgreSQL への切り替え

```env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/metamor
```

---

## ライブラリとして使う

`metamor_llm` パッケージは FastAPI に依存しない独立ライブラリ。他のアプリから直接 import できる。

```python
from metamor_llm import DocumentIntake
from metamor_llm.config import IntakeConfig

client = DocumentIntake(config=IntakeConfig(
    ollama_url="http://localhost:11434",
    model="qwen2.5:7b",
))

# 非同期
result = await client.analyze(data=file_bytes, filename="invoice.pdf", content_type="application/pdf")

# 同期（非同期ランループ不要）
result = client.analyze_sync(data=file_bytes, filename="invoice.pdf", content_type="application/pdf")

# バッチ（最大並列数を指定）
results = await client.analyze_batch(
    files=[{"data": b"...", "filename": "a.pdf", "content_type": "application/pdf"}],
    max_concurrent=3,
)
```

### `IntakeConfig` パラメータ

| パラメータ | デフォルト | 説明 |
|---|---|---|
| `ollama_url` | `http://localhost:11434` | Ollama サーバー URL |
| `model` | `llama3.2` | テキスト解析モデル |
| `vision_model` | `qwen2.5vl:7b` | Vision モデル |
| `max_text_chars` | `12000` | LLM に渡す最大文字数 |
| `llm_temperature` | `0.1` | 温度（低いほど JSON が安定） |
| `num_predict` | `4096` | 最大出力トークン数 |
| `num_ctx` | `8192` | コンテキストウィンドウサイズ |
| `keep_alive` | `10m` | モデルのメモリ保持時間 |
| `retry_attempts` | `3` | LLM 呼び出しのリトライ回数 |

---

## 速度改善について

| 施策 | 効果 |
|---|---|
| SHA-256 キャッシュ | 同じファイルは LLM を呼ばずに即時返却 |
| `format="json"` | Ollama がネイティブで JSON を強制生成→リトライ削減 |
| 温度 0.1 | 決定論的な JSON 出力→解析失敗・リトライを最小化 |
| `num_predict` 上限 | 不要に長い出力を防止 |
| モデルウォームアップ | 起動時にモデルをロードし初回リクエストの遅延を解消 |
| `keep_alive=10m` | リクエスト間でモデルをメモリに保持 |
| SSE ストリーミング | 進捗をリアルタイム表示し体感速度を改善 |
| テンプレート使用 | 値抽出のみ実行（フル解析より高速） |

---

## 精度改善のヒント

```bash
# より高精度なモデルに切り替える
ollama pull qwen2.5:14b

# .env を更新
OLLAMA_MODEL=qwen2.5:14b
```

---

## 開発

```bash
# テスト実行
uv run pytest

# Lint
uv run ruff check app/ metamor_llm/
```

---

## ブランチ構成

| ブランチ | 内容 |
|---|---|
| `main` | ベース（汎用LLM APIのみ） |
| `develop` | 開発ベース |
| `feature/document-intake` | 汎用書類取り込み機能（現行） |

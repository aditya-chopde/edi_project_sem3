# Technology Stack & Dependency Inventory

This document catalogs every language, framework, library, model, storage engine, and development tool verified in the **Itihasa AI** repository (`backend/` and `frontend/`). Installed dependencies are explicitly distinguished from technologies actively invoked in application code.

---

## 1. Programming Languages

| Language | Role | Where Used |
|---|---|---|
| **Python** (`3.14.10` observed in `backend/.venv`) | Primary backend language | FastAPI API (`backend/app/`), ingestion/retrieval services (`backend/app/services/`), evaluation & benchmarking scripts (`backend/scripts/`), and unit/integration tests (`backend/tests/`). |
| **TypeScript** (`5.7.3`) | Primary frontend language | Next.js App Router pages (`frontend/app/`), UI components (`frontend/components/`), API client & type definitions (`frontend/lib/`). |
| **CSS** | Styling & design tokens | Tailwind CSS v4 imports and theme variables in `frontend/app/globals.css`, workspace layout and component styles in `frontend/app/workspace/chat.css`. |
| **HTML / Vanilla JavaScript** | Embedded API tester UI | Self-contained interactive test console served directly by `GET /api-test` in `backend/app/routers/api_test.py`. |
| **SQL (SQLite Dialect)** | DDL migrations & queries | Startup schema inspection, table/index creation, and read-only dataset verification in `backend/app/database.py`, `backend/scripts/build_eval_dataset.py`, and `backend/scripts/verify_eval_dataset.py`. |

---

## 2. Frontend Technologies

| Technology | Version (`package.json`) | Responsibility & Where Used |
|---|---|---|
| **Next.js** | `16.4.6` | Full-stack React framework using the App Router (`frontend/app/layout.tsx`, `page.tsx`, `workspace/page.tsx`, `auth/sign-in/page.tsx`, `auth/sign-up/page.tsx`). Configured in `frontend/next.config.mjs` (`images.unoptimized: true`, `typescript.ignoreBuildErrors: true`, `experimental.agentUpgrade: "security"`). |
| **React & React DOM** | `^19` | Component rendering, hooks (`useState`, `useEffect`, `useCallback`, `useMemo`, `useRef`), and Context API (`ThemeProvider` in `frontend/components/theme-provider.tsx`). |
| **Tailwind CSS & `@tailwindcss/postcss`** | `^4.3.3` | Utility-first styling imported via `@import 'tailwindcss'` in `frontend/app/globals.css` and PostCSS plugin in `frontend/postcss.config.mjs`. Used directly in `frontend/components/ui/button.tsx`; most workspace and landing styles are custom CSS classes in `globals.css` and `workspace/chat.css`. |
| **tw-animate-css** | `^1.4.0` | CSS animation utilities imported in `frontend/app/globals.css`. |
| **shadcn (`base-nova` style)** | `^4.11.0` | Component configuration (`frontend/components.json`) and base stylesheet import (`@import 'shadcn/tailwind.css'` in `globals.css`). |
| **@base-ui/react** | `^1.5.0` | Headless `Button` primitive wrapped by `frontend/components/ui/button.tsx`. |
| **class-variance-authority (CVA)** | `^0.7.1` | Variant/size class composition for `buttonVariants` in `frontend/components/ui/button.tsx`. |
| **clsx & tailwind-merge** | `^2.1.1` / `^3.3.1` | Class-name merging utility `cn()` in `frontend/lib/utils.ts`. |
| **lucide-react** | `^1.16.0` | SVG iconography across landing, auth, workspace, and theme toggle components. |
| **@vercel/analytics** | `1.6.1` | Production-only web analytics (`process.env.NODE_ENV === 'production' && <Analytics />`) in `frontend/app/layout.tsx`. |
| **Browser `localStorage` & `Fetch API`** | Web Standard | Client-side persistence for conversations (`itihasa-ai-conversations-v1`), LLM mode (`itihasa-ai-llm-mode-v1`), theme (`itihasa-theme`), and optional bearer token slot (`itihasa_access_token`); HTTP transport with `AbortController` cancellation in `frontend/lib/api.ts`. |
| **Custom Markdown Renderer** | Internal (`chat-markdown.tsx`) | Zero-dependency parser for headings, bold/italic/code, fenced code blocks, GFM tables, lists, and clickable `[source:...]` / `[chunk_db_id=...]` citation buttons. |

**Routing & State Management:**
- **Routing:** Next.js App Router file-system routes (`/`, `/workspace`, `/auth/sign-in`, `/auth/sign-up`). Note that `/auth/sign-in` and `/auth/sign-up` currently display a testing-mode notice because backend authentication is not implemented.
- **State Management:** React local component state (`useState`/`useRef`) synchronized with `localStorage` for chat persistence and `ThemeContext` (`frontend/components/theme-provider.tsx`) for light/dark theme state.

---

## 3. Backend Technologies

| Technology | Pinned Range (`requirements.txt`) | Observed Version (`.venv`) | Responsibility & Where Used |
|---|---|---|---|
| **FastAPI** | `>=0.115.0,<1.0` | `0.165.0` | ASGI REST API, dependency injection (`Depends(get_session)`), `CORSMiddleware`, `lifespan` startup/shutdown hooks (`backend/app/main.py`), and modular routers (`documents.py`, `query.py`, `api_test.py`). |
| **Uvicorn (`[standard]`)** | `>=0.30.0,<1.0` | `0.55.0` | ASGI HTTP server running `app.main:app`. |
| **Pydantic** | Transitive (FastAPI/SQLModel) | `2.14.4` | Request/response schema validation (`QueryRequest`, `QueryResponse`, `DocumentOut`, `HealthResponse`, `HomeResponse`) in `backend/app/schemas.py`. |
| **python-multipart** | `>=0.0.12,<1.0` | `0.0.34` | Multipart `Form` and `UploadFile` parsing for `POST /api/documents/upload`. |
| **python-dotenv** | `>=1.0.1,<2.0` | `1.2.4` | Loads `backend/.env` at configuration import time (`backend/app/config.py`). |
| **Python `threading` / `queue` / `concurrent.futures`** | Stdlib | — | Bounded single-worker ingestion queue (`ingestion_queue.py`), coalesced batch indexing worker (`indexing.py`), bounded OCR `ThreadPoolExecutor` (`extraction.py`), and thread-safe index locking (`indexes.py`). |

**Authentication & Middleware:**
- **CORS:** `CORSMiddleware` configured with `ITIHASA_CORS_ORIGINS` (default `http://localhost:3000`), `allow_credentials=True`, `allow_methods=["*"]`, `allow_headers=["*"]` (`backend/app/main.py`).
- **Authentication:** None implemented in the backend. (`frontend/lib/api.ts` reads `itihasa_access_token` from `localStorage` if set, but no backend route checks `Authorization` headers.)

---

## 4. Database and Storage

| Technology | Pinned Range (`requirements.txt`) | Observed Version (`.venv`) | Responsibility & Where Used |
|---|---|---|---|
| **SQLite** | Built-in (`sqlite3`) | — | Primary relational store at `backend/dataset/itihasa.db` (configurable via `ITIHASA_DATASET_DIR`), configured with `check_same_thread=False`. |
| **SQLModel & SQLAlchemy** | `>=0.0.22,<1.0` | `0.0.50` | ORM models (`Document`, `Chunk` in `backend/app/models.py`), session management (`backend/app/database.py`), and automated startup schema migrations via `sqlalchemy.inspect` + `ALTER TABLE` / `CREATE INDEX`. |
| **FAISS (`faiss-cpu`)** | `>=1.8.0,<2.0` | `1.16.0` | Exact dense vector index (`faiss.IndexFlatIP`, 768-D float32) persisted at `backend/dataset/index/faiss.index` with chunk-ID mapping at `faiss_meta.pkl`. |
| **Pickle (`pickle`)** | Stdlib | — | Atomic serialization (`*.tmp` + `Path.replace`) of FAISS metadata (`faiss_meta.pkl`) and pre-tokenized BM25 state (`bm25.pkl`). |
| **Local Filesystem (`raw/`, `processed/`)** | Stdlib (`pathlib`, `shutil`) | — | Raw uploaded bytes stored under `backend/dataset/raw/<document_id>/<filename>`; chunk exports stored as UTF-8 JSON Lines at `backend/dataset/processed/doc_<document_id>_chunks.jsonl`. |

---

## 5. AI/ML, NLP, and Document Processing Technologies

| Technology / Model | Pinned Range / Identifier | Observed Version (`.venv`) | Responsibility & Where Used |
|---|---|---|---|
| **Sentence Transformers** | `>=3.1.0,<6.0` | `5.7.0` | Loads and executes both the bi-encoder embedding model (`SentenceTransformer`) and cross-encoder reranker (`CrossEncoder`) with model weights cached in `backend/dataset/models/`. |
| **PyTorch (`torch`)** | Transitive (`sentence-transformers`) | `2.15.0` | Tensor runtime for embedding and reranking inference; hardware selection (`cuda` → `xpu` → `mps` → `cpu`) in `backend/app/services/device.py`. |
| **Embedding Model** | `intfloat/multilingual-e5-base` (default) | Cached locally | 768-dimensional L2-normalized multilingual dense embeddings with `passage: ` and `query: ` prefixes (`backend/app/services/embeddings.py`). |
| **Reranker Model** | `BAAI/bge-reranker-v2-m3` (default) | Cached locally | Cross-encoder pairwise scoring over top `FUSED_TOP_K=10` candidates (`max_length=512`, `batch_size=8`) in `backend/app/services/reranking.py`. |
| **rank-bm25** | `>=0.2.2,<1.0` | `0.2.2` | `BM25Okapi` sparse lexical retrieval over Unicode/IAST-folded and Sanskrit-stemmed tokens (`backend/app/services/indexes.py`). |
| **Google GenAI SDK (`google-genai`)** | `>=1.0.0,<2.0` | `3.7.0` | Calls Gemini (`gemini-3.5-flash-lite` default) in strict JSON mode (`response_mime_type="application/json"`) for grounded answer generation and cross-lingual Sanskrit query rewriting (`backend/app/services/llm.py`). |
| **Ollama HTTP API** | Local service (`OLLAMA_BASE_URL`, default `http://127.0.0.1:11434`) | External service (`qwen2.5-coder:7b` default) | Local LLM inference via `POST /api/chat` (`urllib.request.urlopen`), configured with `format="json"`, `temperature=0`, `keep_alive="15m"`, `num_predict=160`, `num_thread=8` (`backend/app/services/llm.py`). |
| **LangChain Text Splitters** | `>=0.3.8,<1.0` | `1.2.0` | `RecursiveCharacterTextSplitter` with regex hierarchical separators and `keep_separator="start"` (`backend/app/services/chunking.py`). |
| **tiktoken** | `>=0.9.0,<1.0` | `0.14.0` | Token-length measurement (`cl100k_base` encoding, `disallowed_special=()`) for page-aligned chunking (`backend/app/services/chunking.py`). |
| **langdetect** | `>=1.0.9,<2.0` | `1.0.9` | Deterministic (`DetectorFactory.seed = 0`) query language classification (`en`, `hi`, `mr`) after rule-based Sanskrit checks (`backend/app/services/retrieval.py`). |
| **PyMuPDF (`pymupdf` / `fitz`)** | `>=1.24.0,<2.0` | `1.28.2` | PDF text-layer extraction and 300 DPI RGB page rasterization for OCR fallback (`backend/app/services/extraction.py`). |
| **pytesseract + Tesseract OCR** | `>=0.3.13,<1.0` + system binary | `0.3.13` / Tesseract `5.5.5` | OCR on images and scanned PDF pages (<50 extracted chars) using `TESSERACT_LANGS` (default `eng+hin+mar`). *(Note: host check showed only `eng` and `osd` tessdata installed locally.)* |
| **OpenCV (`opencv-python-headless`) & Pillow & NumPy** | `>=4.10.0.84,<5.0` / `>=10.4.0,<12.0` | `4.14.0.94` / `11.3.0` / `2.5.5` | Image loading, RGB-to-grayscale conversion, and Otsu thresholding prior to OCR (`backend/app/services/extraction.py`), plus vector/array math across indexing and evaluation. |
| **python-docx & ebooklib & `html.parser`** | `>=1.1.2,<2.0` / `>=0.18,<1.0` | `1.2.0` / `0.21` | Text extraction from `.docx`, `.epub`, and `.htm`/`.html` files (`backend/app/services/extraction.py`). |

---

## 6. Infrastructure, Testing, Evaluation & Development Tools

| Tool / Component | Where Used | Responsibility |
|---|---|---|
| **Git** | `.gitignore`, `backend/.gitignore`, `frontend/.gitignore` | Version control; excludes `backend/dataset/`, `backend/.env`, `.venv/`, `questions.txt`, `node_modules/`, `.next/`. |
| **Python `unittest` & `pytest` patterns** | `backend/tests/` | Automated regression suite (`test_device_selection.py`, `test_pipeline_optimization.py`, `test_retrieval_quality.py` use `unittest`; `test_evaluation_scripts.py` uses `pytest` `tmp_path` fixtures). |
| **Custom Evaluation & Benchmark Scripts** | `backend/scripts/` | Deterministic identifier dataset generation (`build_eval_dataset.py`), dataset integrity verification (`verify_eval_dataset.py`), retrieval-only evaluation (`run_eval_v2.py`), live API test suite runner (`run_query_suite.py`), SQLite/BM25/FAISS microbenchmarks (`benchmark_hot_paths.py`, `benchmark_embedding_batches.py`), and batch upload utilities (`upload_html_folder.py`, `upload_ramayana_html.py`). |
| **Python `logging` & `resource`** | `backend/app/main.py`, `ingest.py`, `retrieval.py` | Structured stage-timing logs (`ITIHASA_LOG_LEVEL`, default `INFO`) and Unix peak RSS memory reporting (`resource.getrusage`). |
| **pnpm / npm** | `frontend/package.json`, `pnpm-lock.yaml`, `package-lock.json` | Frontend package management (`packageManager: "pnpm@12.3.4"`, lockfiles for both `pnpm` and `npm`). |

---

## 7. Complete Dependency Inventory

### Backend Core Dependencies (`backend/requirements.txt`)

| Dependency | Category | Purpose | Actual Usage in Codebase |
|---|---|---|---|
| `fastapi` | Web Framework | REST API & ASGI lifecycle | `app/main.py`, `app/routers/*.py` |
| `uvicorn[standard]` | ASGI Server | Serve FastAPI app | CLI runtime (`uvicorn app.main:app`) |
| `sqlmodel` | ORM / DB | SQLite tables & queries | `app/models.py`, `app/database.py`, `app/services/*` |
| `pymupdf` | PDF Processing | Text extraction & 300 DPI rasterizing | `app/services/extraction.py`, `tests/test_pipeline_optimization.py` |
| `pytesseract` | OCR | Python wrapper for Tesseract | `app/services/extraction.py` |
| `Pillow` | Image Processing | Image decoding & pixel buffer conversion | `app/services/extraction.py` |
| `opencv-python-headless` | Image Preprocessing | Grayscale + Otsu thresholding | `app/services/extraction.py` |
| `sentence-transformers` | Embeddings & Reranking | `SentenceTransformer` & `CrossEncoder` | `app/services/embeddings.py`, `app/services/reranking.py` |
| `langchain-text-splitters` | Text Chunking | `RecursiveCharacterTextSplitter` | `app/services/chunking.py` |
| `tiktoken` | Tokenization | `cl100k_base` token counter | `app/services/chunking.py` |
| `faiss-cpu` | Vector Search | `IndexFlatIP`, `IDSelectorBatch` | `app/services/indexes.py`, `scripts/benchmark_hot_paths.py` |
| `rank-bm25` | Lexical Search | `BM25Okapi` scoring & batch scoring | `app/services/indexes.py`, `scripts/benchmark_hot_paths.py` |
| `langdetect` | NLP | Query language identification | `app/services/retrieval.py` |
| `google-genai` | LLM Client | Gemini API generation & JSON mode | `app/services/llm.py` |
| `python-docx` | Document Parsing | `.docx` paragraph extraction | `app/services/extraction.py` |
| `ebooklib` | Document Parsing | `.epub` section extraction | `app/services/extraction.py` |
| `python-multipart` | HTTP Uploads | Multipart form-data parsing | `app/routers/documents.py` (`UploadFile`, `Form`) |
| `python-dotenv` | Configuration | Load `.env` into environment | `app/config.py` |

### Frontend Core & Dev Dependencies (`frontend/package.json`)

| Dependency | Type | Category | Actual Usage in Codebase |
|---|---|---|---|
| `next` | Core | Framework | App Router pages & build (`next.config.mjs`) |
| `react`, `react-dom` | Core | UI Library | All `.tsx` pages and components |
| `@base-ui/react` | Core | UI Primitives | `ButtonPrimitive` in `components/ui/button.tsx` |
| `class-variance-authority` | Core | Styling | `cva` variants in `components/ui/button.tsx` |
| `clsx`, `tailwind-merge` | Core | Styling | `cn()` helper in `lib/utils.ts` |
| `lucide-react` | Core | Icons | `app/page.tsx`, `app/workspace/page.tsx`, `app/auth/*`, `theme-toggle.tsx` |
| `tw-animate-css` | Core | CSS Animations | Imported in `app/globals.css` |
| `shadcn` | Core | Design System | `shadcn/tailwind.css` imported in `app/globals.css` |
| `@vercel/analytics` | Core | Telemetry | Production-only `<Analytics />` in `app/layout.tsx` |
| `typescript`, `@types/*` | Dev | Type Checking | `tsconfig.json`, `tsc --noEmit` |
| `tailwindcss`, `@tailwindcss/postcss`, `postcss` | Dev | CSS Build | `postcss.config.mjs`, `app/globals.css` |

### Installed vs. Unused / Stray Artifacts Observed

- **`ragas` and `datasets` (in `backend/.venv`):** Console scripts exist in `backend/.venv/bin/`, but neither package is declared in `backend/requirements.txt` nor imported in `backend/app/` or `backend/scripts/`.
- **`.csv` extension support (`config.py` / `frontend/lib/api.ts` vs `extraction.py`):** `.csv` is listed in `SUPPORTED_EXTENSIONS` and `supportedDocumentExtensions`, so `/api/documents/upload` accepts `.csv` files, but `extract_document()` in `backend/app/services/extraction.py` does not implement a `.csv` handler and raises `ValueError("Unsupported file type: .csv")`.
- **`backend/package-lock.json`:** An empty 86-byte npm lockfile (`"packages": {}`) exists in `backend/` and has no role in backend execution.
- **`backend/itihasa.db`:** A separate 16.5 MB SQLite file (1 indexed document, 82 chunks) sits in `backend/`; the active runtime database configured by `backend/app/config.py` is `backend/dataset/itihasa.db`.

### External Services & System Binaries

| External Dependency | Purpose | Required When |
|---|---|---|
| **Google Gemini API** (`GEMINI_API_KEY`) | Cloud LLM generation & Sanskrit query rewriting | `llm_mode="gemini"` or `"ollama_fallback"` fallback trigger |
| **Ollama Server** (`OLLAMA_BASE_URL`, default `http://127.0.0.1:11434`) | Local LLM inference (`qwen2.5-coder:7b` default) | `llm_mode="ollama"` or `"ollama_fallback"` primary path |
| **Tesseract OCR Binary** (`tesseract` + `eng`/`hin`/`mar` tessdata) | OCR extraction for images and scanned PDFs | Uploading images or PDF pages with `< 50` extracted characters |
| **HuggingFace Hub** | Initial download of `intfloat/multilingual-e5-base` & `BAAI/bge-reranker-v2-m3` | First run when `backend/dataset/models/` cache is empty |

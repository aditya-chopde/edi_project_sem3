# Itihasa AI

**Cross-Lingual Retrieval-Augmented Generation (RAG) for Indian Historical Literature**

Itihasa AI pairs a **Next.js 16 / React 19** research workspace with a **FastAPI** backend to ingest historical documents (Sanskrit, Hindi, Marathi, English, and multilingual archives) and answer questions in the user's chosen language with **page- and chunk-level citations**.

> [!NOTE]
> Detailed technical references live in:
> - [Architecture & API Reference](docs/ARCHITECTURE.md)
> - [Algorithms & Mathematical Methodologies](docs/ALGORITHMS.md)
> - [Technology Stack & Dependency Inventory](docs/TECH_STACK.md)

---

## 1. Project Overview

Historical primary sources across the Indian subcontinent span multiple scripts (Devanagari, Latin IAST transliteration, ASCII transliteration) and languages (Sanskrit, Hindi, Marathi, English). Standard single-vector search struggles when a user asks a question in English, Hindi, or Marathi about a corpus whose primary sources are in Sanskrit IAST or Devanagari, or when exact verse/line identifiers (e.g., `06024047a`) are referenced.

Itihasa AI solves this through a **hybrid dense + sparse retrieval pipeline** backed by:
- **Exact Dense Semantic Search:** `intfloat/multilingual-e5-base` (768-D L2-normalized vectors) indexed in `faiss.IndexFlatIP`.
- **Sanskrit-Aware Lexical Search:** `BM25Okapi` with Unicode NFC/NFKD diacritic folding, Latin Sanskrit case-suffix stemming, and Devanagari-to-IAST query transliteration.
- **Rank Aggregation & Neural Reranking:** Reciprocal Rank Fusion (`k=60`) followed by pairwise cross-encoder reranking (`BAAI/bge-reranker-v2-m3`).
- **Dual-Mode Grounded Generation:** Local Ollama (`qwen2.5-coder:7b` default) and/or Google Gemini (`gemini-3.5-flash-lite` default) in strict JSON mode with server-side citation allow-listing.

---

## 2. Problem Statement & Objectives

### Problem Statement
Researchers and students exploring Indian historical and classical corpora face three core barriers:
1. **Cross-Lingual & Cross-Script Gap:** Questions asked in English, Hindi, or Marathi must retrieve passages encoded in Devanagari or Romanized IAST Sanskrit.
2. **Citation & Provenance Loss:** Generic LLM answers frequently hallucinate verse numbers, speakers, or page references without verifiable primary-source excerpts.
3. **Heterogeneous Document Formats:** Archives mix digital PDFs, scanned manuscripts requiring OCR, HTML editions, EPUBs, DOCX files, and plain text.

### Project Objectives
- Ingest multi-format historical documents through a fault-tolerant, deduplicated, page-aligned asynchronous pipeline.
- Combine semantic embeddings, Sanskrit-normalized BM25 lexical matching, RRF, and cross-encoder reranking with optional metadata filters (`book_number`, `parvan`, `line_id`, `section_header`).
- Enforce server-side citation allow-listing so only retrieved `chunk_db_id`s are returned as verifiable evidence cards.
- Support offline/local inference via Ollama, cloud inference via Gemini, or automatic fallback (`ollama_fallback`).

---

## 3. Key Features

- **Cross-Lingual Q&A:** Accepts questions in English, Hindi, Marathi, or Sanskrit (Devanagari/IAST/ASCII) and generates answers in `Auto` (matched to question), `English`, `Hindi`, `Marathi`, `Hinglish`, or `Sanskrit`.
- **Hybrid Retrieval + Neural Reranking:** Combines FAISS `IndexFlatIP` (top 30), Sanskrit-normalized `BM25Okapi` (top 30), Reciprocal Rank Fusion (`k=60`, top 10), and `BAAI/bge-reranker-v2-m3` (top 5).
- **Conditional Sanskrit Query Rewriting:** Automatically generates Devanagari/IAST search variants only when the input is Sanskrit or when initial non-Sanskrit dense/sparse overlap is `< 2` over structured Sanskrit sources—avoiding unnecessary LLM latency on well-matched queries.
- **Domain-Aware Epic & Speaker Routing:** Scopes queries mentioning the Bhagavad Gita, Ramayana, or Mahabharata to the corresponding source files and uses paired speaker-marker lookup (`धृतराष्ट्र उवाच` / `संजय उवाच`) for Gita narrator queries.
- **Page-Aligned Ingestion & OCR:** Extracts text from `.pdf` (native text layer + 300 DPI Otsu-binarized Tesseract OCR fallback when `< 50` chars/page), `.png`/`.jpg`/`.jpeg`/`.tiff`/`.tif`/`.bmp`, `.htm`/`.html`, `.txt`, `.md`, `.docx`, and `.epub`.
- **SHA-256 Deduplication & Crash Recovery:** Streams uploads through SHA-256 hashing to reuse existing records and recovers interrupted ingestion jobs at backend startup.
- **Research Workspace UI (`frontend/`):** Chat interface with inline clickable citations (`[chunk_db_id=...]`), collapsible source cards with reranker scores, live document upload/polling, an Archive manager, a Research health dashboard, and light/dark themes. Conversations and LLM mode preferences persist locally in browser `localStorage`.

---

## 4. Technology Stack

| Layer | Technologies |
|---|---|
| **Frontend** | Next.js `16.4.6`, React `19`, TypeScript `5.7.3`, Tailwind CSS v4 (`@tailwindcss/postcss`), `@base-ui/react`, `class-variance-authority`, `lucide-react`, `@vercel/analytics` |
| **Backend API** | Python `3.14` (`.venv`), FastAPI `0.165.0`, Uvicorn `0.55.0`, Pydantic `2.14.4`, `python-multipart`, `python-dotenv` |
| **Database & Storage** | SQLite (`backend/dataset/itihasa.db`), SQLModel `0.0.50`, SQLAlchemy, JSONL exports (`processed/`), Pickle (`faiss_meta.pkl`, `bm25.pkl`) |
| **Search & AI/ML** | `faiss-cpu` (`IndexFlatIP`), `rank-bm25` (`BM25Okapi`), `sentence-transformers` (`intfloat/multilingual-e5-base`, `BAAI/bge-reranker-v2-m3`), PyTorch `2.15.0`, `langdetect`, `google-genai`, Ollama HTTP API |
| **Document & Text Processing** | `pymupdf` (`fitz`), `pytesseract` + Tesseract `5.5.5`, `opencv-python-headless`, `Pillow`, `langchain-text-splitters`, `tiktoken` (`cl100k_base`), `python-docx`, `ebooklib` |

> See [docs/TECH_STACK.md](docs/TECH_STACK.md) for exact version ranges, observed package versions, and distinction between declared vs. active dependencies.

---

## 5. System Architecture

```mermaid
flowchart LR
    Browser["Next.js Frontend\n(localhost:3000)"] <-->|"HTTP JSON / Multipart"| API["FastAPI Backend\n(localhost:8000)"]
    API <--> DB[("SQLite\nitihasa.db")]
    API --> IQ["Ingestion Queue\n(max=32, 1 thread)"]
    IQ --> Pipeline["Extract -> Chunk (512/90)\n-> Embed (E5) -> Export JSONL"]
    Pipeline --> IDXQ["Indexing Queue\n(coalesce 250ms / 16 docs)"]
    IDXQ --> Indexes["FAISS IndexFlatIP\n+ BM25Okapi"]
    API --> Query["Hybrid Query Engine\n(Dense + Sparse + RRF + Rerank)"]
    Query <--> Indexes
    Query <--> Reranker["BAAI/bge-reranker-v2-m3"]
    Query <--> LLM["Ollama (local) /\nGemini API"]
```

- **Local Corpus Snapshot (`backend/dataset/itihasa.db`):** As inspected on disk, the runtime SQLite database (`261.8 MB`) contains **673** `document` rows (**672** `indexed`, **1** `failed`) and **316,812** `chunk` rows, matched by **316,812** 768-D FAISS vectors (`929 MB`) and **316,812** BM25 entries (`607 MB`).
- Full component diagrams, request/response lifecycles, and startup recovery mechanics are documented in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## 6. Project Directory Structure

```text
edi_project_sem3/
├── README.md                              # Project documentation (this file)
├── docs/
│   ├── ALGORITHMS.md                      # Mathematical foundations & algorithm specs
│   ├── ARCHITECTURE.md                    # System architecture, APIs & DB schema
│   └── TECH_STACK.md                      # Complete dependency & environment inventory
├── backend/
│   ├── .env.example                       # Environment variable template
│   ├── requirements.txt                   # Pinned Python dependency ranges
│   ├── query_test_suite.json              # 26-query end-to-end API test suite & results
│   ├── app/
│   │   ├── main.py                        # FastAPI app, CORS, lifespan & /health
│   │   ├── config.py                      # Env-backed paths & RAG hyperparameters
│   │   ├── database.py                    # SQLite engine & idempotent DDL migrations
│   │   ├── models.py                      # SQLModel Document & Chunk tables
│   │   ├── schemas.py                     # Pydantic request/response schemas
│   │   ├── routers/
│   │   │   ├── documents.py               # /api/documents upload, list, status, delete
│   │   │   ├── query.py                   # /api/query endpoint
│   │   │   └── api_test.py                # /api-test embedded HTML/JS test console
│   │   └── services/
│   │       ├── chunking.py                # Page-local structural tiktoken chunker
│   │       ├── device.py                  # Auto accelerator selection (cuda/xpu/mps/cpu)
│   │       ├── embeddings.py              # Multilingual E5 passage/query embeddings
│   │       ├── exports.py                 # Atomic per-document JSONL chunk export
│   │       ├── extraction.py              # PDF, Otsu+OCR, HTML, DOCX, EPUB extractors
│   │       ├── indexes.py                 # FAISS, BM25, Sanskrit tokenizer, IAST, RRF
│   │       ├── indexing.py                # Coalescing bounded indexing worker thread
│   │       ├── ingest.py                  # End-to-end ingestion state machine
│   │       ├── ingestion_queue.py         # Bounded ingestion worker & crash recovery
│   │       ├── llm.py                     # Ollama / Gemini client, retries & JSON parsing
│   │       ├── metadata.py                # Line-ID, parvan & section header extractor
│   │       ├── reranking.py               # BGE cross-encoder reranker wrapper
│   │       └── retrieval.py               # Hybrid query orchestration & citation filter
│   ├── scripts/
│   │   ├── benchmark_embedding_batches.py # CPU embedding batch-size microbenchmark
│   │   ├── benchmark_hot_paths.py         # SQLite, BM25 & FAISS synthetic microbenchmark
│   │   ├── build_eval_dataset.py          # Deterministic line-ID eval dataset builder
│   │   ├── run_eval_v2.py                 # Retrieval-only evaluation runner
│   │   ├── run_query_suite.py             # Live API 26-query suite runner
│   │   ├── upload_html_folder.py          # Queue-paced recursive HTML uploader
│   │   ├── upload_ramayana_html.py        # Ramayana HTML batch uploader
│   │   └── verify_eval_dataset.py         # Eval dataset integrity checker
│   ├── tests/
│   │   ├── test_device_selection.py       # GPU/CPU device resolution tests
│   │   ├── test_evaluation_scripts.py     # Pytest suite for eval builder & metrics
│   │   ├── test_pipeline_optimization.py  # Ingestion, dedup, migration, batching, OCR tests
│   │   └── test_retrieval_quality.py      # Hybrid retrieval, Sanskrit & LLM fallback tests
│   └── dataset/                           # Runtime data (gitignored): itihasa.db, raw/, processed/, index/, models/, evaluation/
└── frontend/
    ├── .env.example                       # NEXT_PUBLIC_ITIHASA_API_URL template
    ├── package.json                       # Next.js 16 / React 19 dependencies
    ├── next.config.mjs                    # Next.js configuration
    ├── app/
    │   ├── layout.tsx                     # Root shell, theme init, Vercel Analytics
    │   ├── page.tsx                       # Landing page with live archive status
    │   ├── globals.css                    # Tailwind v4 & base/landing/auth styles
    │   ├── auth/
    │   │   ├── sign-in/page.tsx           # Testing-mode sign-in notice
    │   │   └── sign-up/page.tsx           # Testing-mode sign-up notice
    │   └── workspace/
    │       ├── page.tsx                   # Chat, Archive, Research & Settings views
    │       └── chat.css                   # Workspace theme & component stylesheet
    ├── components/
    │   ├── chat-markdown.tsx              # Markdown & clickable citation renderer
    │   ├── theme-provider.tsx             # Light/dark theme context provider
    │   ├── theme-toggle.tsx               # Theme switch button
    │   └── ui/button.tsx                  # Base UI + CVA button primitive
    └── lib/
        ├── api.ts                         # Typed backend Fetch API client
        ├── chat-types.ts                  # Conversation & message TypeScript types
        └── utils.ts                       # clsx + tailwind-merge cn() utility
```

---

## 7. Algorithms & Core Methodologies

Itihasa AI implements 15 distinct algorithmic and heuristic components across ingestion, indexing, retrieval, reranking, and evaluation:

1. **Streaming SHA-256 Deduplication** (`documents.py`): $O(B)$ byte-exact hashing in `1 MiB` blocks paired with SQLite partial unique index `uq_document_content_sha256`.
2. **Adaptive PDF & Otsu-Binarized OCR** (`extraction.py`): Direct PyMuPDF text extraction for pages with $\ge 50$ characters; 300 DPI RGB rasterization, grayscale conversion, and Otsu global thresholding ($t^* = \arg\max_t \omega_0(t)\omega_1(t)(\mu_0(t)-\mu_1(t))^2$) before parallel Tesseract OCR.
3. **Page-Local Structural Chunking** (`chunking.py`, `metadata.py`): Segments pages by Markdown/tilde headers and 9-character Sanskrit line IDs (`01001065a`), then applies `RecursiveCharacterTextSplitter` (`cl100k_base`, 512 tokens, 90 overlap). Metadata is prepended to `embedding_text` while keeping clean excerpts for citations.
4. **Multilingual E5 Embeddings** (`embeddings.py`): `intfloat/multilingual-e5-base` with `"passage: "` / `"query: "` prefixes and L2 normalization.
5. **Exact Cosine Similarity via FAISS `IndexFlatIP`** (`indexes.py`): Exact inner-product search over unit vectors with `IDSelectorBatch` metadata pre-filtering.
6. **Devanagari-to-IAST Transliteration & Sanskrit Sparse Tokenization** (`indexes.py`): Deterministic transducer (`devanagari_to_iast`) plus Unicode NFC/NFKD Latin diacritic folding and Sanskrit case-suffix stemming (`_tokens`).
7. **Filtered `BM25Okapi` with Quickselect Top-k** (`indexes.py`): `get_batch_scores` on eligible documents + `np.partition` partial selection ($O(M + k \log k)$).
8. **Reciprocal Rank Fusion** (`indexes.py`): $\text{RRF}(d) = \sum_j \frac{1}{60 + r_j(d)}$ fusing dense (`top 30`) and sparse (`top 30`) lists to `top 10`.
9. **Cross-Encoder Reranking** (`reranking.py`): `BAAI/bge-reranker-v2-m3` (`max_length=512`, `batch_size=8`) selecting the final `top 5` passages.
10. **Conditional Query Rewriting, Epic Scoping & Citation Allow-Listing** (`retrieval.py`, `llm.py`): Reduces latency and prevents hallucinated chunk IDs.

> Full formulas, step-by-step walkthroughs, and time/space complexity analyses are in [docs/ALGORITHMS.md](docs/ALGORITHMS.md).

---

## 8. API & Database Summary

### Endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/` | Welcome status (`HomeResponse`) |
| `GET` | `/health` | Live dense vector & sparse document counts (`HealthResponse`) |
| `GET` | `/api-test` | Built-in HTML/JS API testing page |
| `POST` | `/api/auth/register` | Create an account and issue a bearer token |
| `POST` | `/api/auth/login` | Sign in and issue a bearer token |
| `GET` | `/api/auth/me` | Return the authenticated account |
| `POST` | `/api/auth/logout` | Revoke the current bearer token |
| `GET` | `/api/chats` | List the authenticated user's conversations |
| `PUT` | `/api/chats/{conversation_id}` | Create or update an owned conversation |
| `DELETE` | `/api/chats/{conversation_id}` | Delete an owned conversation |
| `DELETE` | `/api/chats` | Clear the authenticated user's conversations |
| `POST` | `/api/documents/upload` | Multipart document upload (`202 Accepted`, SHA-256 dedup) |
| `GET` | `/api/documents` | List all documents (`created_at DESC`) |
| `GET` | `/api/documents/{document_id}` | Poll ingestion status & progress (`0–100%`) |
| `DELETE` | `/api/documents/{document_id}` | Delete document, chunks, files & rebuild indexes (`204`) |
| `POST` | `/api/query` | Run hybrid RAG query with optional metadata filters & chat history |

### Database Schema

The active SQLite database is `backend/dataset/itihasa.db`. It stores:
- **`document`**: `id` (PK), `title`, `filename`, `file_type`, `content_sha256` (unique partial index), `language`, `historical_period`, `source_url`, `status`, `progress_percent`, `progress_detail`, `error`, `num_pages`, `num_chunks`, `created_at`.
- **`chunk`**: `id` (PK), `document_id` (FK → `document.id`, cascade delete), `chunk_index`, `text`, `page_start`, `page_end`, `language`, `book_number`, `parvan`, `line_id`, `line_ids` (JSON), `section_header`.
- **`user`**: account ID, unique username, scrypt password hash, and creation time.
- **`authtoken`**: SHA-256 bearer-token digest, owning user ID, and expiry time.
- **`chatconversation`**: conversation metadata, JSON messages, and owning user ID.

Usernames are case-insensitive and must contain 3–32 letters, digits, `.`, `_`, or `-`.
Passwords must be 8–128 characters. Chats require a valid bearer token and are isolated by
owner; the frontend stores the token in browser `localStorage`. Existing browser-local chat
history is not automatically imported into a new account.

> Full request/response schemas, validation regexes, and ER diagram are in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## 9. Installation and Setup

### Prerequisites
- **Python 3.11+** (verified with Python `3.14.10` in `backend/.venv`)
- **Node.js 20+** and **pnpm** (`12.3.4` declared in `frontend/package.json`) or **npm**
- **Tesseract OCR** binary (`tesseract`) + language packs matching `TESSERACT_LANGS` (default `eng+hin+mar`; note: scanned Hindi/Marathi PDFs require `hin`/`mar` tessdata installed on the host)
- **Ollama** (optional, for local `ollama` / `ollama_fallback` LLM modes) and/or a **Google Gemini API key**

### 1. Backend Installation

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

### 2. Frontend Installation

```bash
cd frontend
pnpm install
# or: npm install
```

### 3. Environment Configuration

Copy the example environment files and populate your local values:

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
```

---

## 10. Environment Variables

### Backend (`backend/.env` — Reference from `backend/.env.example` and `backend/app/config.py`)

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | *(unset)* | Google Gemini API key (required for `gemini` mode or `ollama_fallback` fallback) |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` | Gemini model identifier |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local Ollama server base URL |
| `OLLAMA_MODEL` | `qwen2.5-coder:7b` | Ollama model tag |
| `OLLAMA_TIMEOUT_SECONDS` | `30` | HTTP timeout for Ollama requests (`> 0`) |
| `ITIHASA_OLLAMA_KEEP_ALIVE` | `15m` | How long Ollama keeps the model loaded in memory |
| `ITIHASA_OLLAMA_NUM_PREDICT` | `160` | Maximum generated tokens per Ollama call (`>= 1`) |
| `ITIHASA_OLLAMA_NUM_THREAD` | `8` | CPU thread count passed to Ollama (`>= 1`) |
| `ITIHASA_DATASET_DIR` | `backend/dataset` | Root directory for SQLite DB, raw uploads, JSONL exports, indexes, and model cache |
| `ITIHASA_CHUNK_SIZE` | `512` | Target token count per chunk (`cl100k_base`) |
| `ITIHASA_CHUNK_OVERLAP` | `90` | Token overlap between split chunks |
| `ITIHASA_TIKTOKEN_ENCODING` | `cl100k_base` | `tiktoken` encoding name |
| `ITIHASA_EMBEDDING_MODEL` | `intfloat/multilingual-e5-base` | HuggingFace embedding model (changing triggers full FAISS re-embedding on startup) |
| `ITIHASA_EMBEDDING_DEVICE` | `auto` | `auto`, `cpu`, `cuda[:idx]`, `xpu[:idx]`, or `mps` |
| `ITIHASA_EMBEDDING_BATCH_SIZE` | `32` | Batch size for passage/query embedding |
| `ITIHASA_RERANKER_MODEL` | `BAAI/bge-reranker-v2-m3` | Cross-encoder reranker model |
| `ITIHASA_RERANKER_DEVICE` | `auto` | `auto`, `cpu`, `cuda[:idx]`, `xpu[:idx]`, or `mps` |
| `ITIHASA_RERANKER_MAX_LENGTH` | `512` | Max token pair length for cross-encoder |
| `ITIHASA_RERANKER_BATCH_SIZE` | `8` | Batch size for cross-encoder prediction |
| `TESSERACT_LANGS` | `eng+hin+mar` | Tesseract `-l` language packs |
| `ITIHASA_OCR_WORKERS` | `2` | Max parallel OCR worker threads (`>= 1`) |
| `ITIHASA_CORS_ORIGINS` | `http://localhost:3000` | Comma-separated allowed CORS origins |
| `ITIHASA_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL` |

### Frontend (`frontend/.env.local` — Reference from `frontend/.env.example`)

| Variable | Default | Description |
|---|---|---|
| `NEXT_PUBLIC_ITIHASA_API_URL` | `http://localhost:8000` | Base URL of the FastAPI backend |

---

## 11. Running the Application

### Start the Backend Server

```bash
cd backend
source .venv/bin/activate
uvicorn app.main:app --reload
```

- API root: `http://localhost:8000`
- Swagger OpenAPI docs: `http://localhost:8000/docs`
- Built-in API tester: `http://localhost:8000/api-test`

### Start the Frontend Development Server

```bash
cd frontend
pnpm dev
# or: npm run dev
```

- Landing page: `http://localhost:3000`
- Research workspace: `http://localhost:3000/workspace`

### Production Frontend Build

```bash
cd frontend
pnpm build && pnpm start
# or: npm run build && npm run start
```

### Batch Ingestion Scripts

```bash
cd backend
# Upload Ramayana HTML files
python scripts/upload_ramayana_html.py

# Recursively upload an HTML directory paced to queue capacity (max 24 active docs)
python scripts/upload_html_folder.py /path/to/html_folder --max-active 24 --poll-seconds 10
```

---

## 12. Testing & Benchmarking

### Unit & Integration Tests

> [!IMPORTANT]
> Run `unittest` with `ITIHASA_DATASET_DIR` pointed to a temporary directory so tests do not load or mutate the production `backend/dataset/` corpus:
>
> ```bash
> cd backend
> ITIHASA_DATASET_DIR=/tmp/itihasa_test_ds .venv/bin/python -m unittest discover -s tests -p "test_*.py" -v
> ```
>
> And run the `pytest`-based evaluation script tests (`tests/test_evaluation_scripts.py`) with:
>
> ```bash
> cd backend
> PYTHONPATH=. .venv/bin/pytest tests/test_evaluation_scripts.py -v
> ```

### Frontend Type Checking

```bash
cd frontend
./node_modules/.bin/tsc --noEmit
```

### Retrieval Evaluation & Microbenchmarks

```bash
cd backend
# Build & verify deterministic English line-identifier evaluation dataset
python scripts/build_eval_dataset.py --count 45 --seed 42
python scripts/verify_eval_dataset.py

# Run retrieval-only evaluation (add --include-reranking to measure CrossEncoder)
python scripts/run_eval_v2.py

# Run 26-query end-to-end suite against a live backend server
python scripts/run_query_suite.py

# Run synthetic DB/FAISS/BM25 and CPU embedding batch microbenchmarks
python scripts/benchmark_hot_paths.py --chunks 3000 --trials 3
python scripts/benchmark_embedding_batches.py --passages 64 --trials 2 --batch-sizes 16 32 64
```

---

## 13. Performance, Security & Limitations

### Performance Characteristics
- **CPU Reranker Bottleneck:** In recorded evaluation runs (`eval_results_identifier_pilot.json`), `BAAI/bge-reranker-v2-m3` accounted for `~33.8 s` median latency per query on CPU, whereas dense FAISS (`~88.9 ms` median), sparse BM25 (`~694.9 ms` median), and RRF (`~6.0 ms` median) completed in under `1 s` combined (`eval_results_identifier_en.json`). Using CUDA/XPU/MPS acceleration via `ITIHASA_RERANKER_DEVICE` substantially lowers reranking latency.
- **Full-Corpus BM25 Rebuild Cost:** Because `rank_bm25` has no incremental add API, `add_document_batch()` rebuilds BM25 over all 316,812 chunks per coalesced batch (up to 16 docs / 250 ms), and `DELETE /api/documents/{id}` triggers synchronous `rebuild_all()`.
- **Memory Footprint:** The in-memory FAISS index (`929 MB`), BM25 object + tokenized corpus (`607 MB`), and loaded transformer weights (`multilingual-e5-base` + `bge-reranker-v2-m3`) require multi-GB RAM at runtime.

### Security Posture (Verified)
- **Authentication:** Account registration, login, current-user, and logout endpoints are available under `/api/auth`. Passwords are stored as salted scrypt hashes; only SHA-256 token digests are stored in SQLite. Tokens expire after 30 days and can be revoked at logout. Chat endpoints require bearer authentication and enforce per-user ownership.
- **Unauthenticated RAG APIs:** `/api/documents/*`, `/api/query`, `/api-test`, and system health endpoints remain unauthenticated. The account feature protects workspace access and chat persistence, but does not restrict direct access to corpus or query APIs.
- **Input & Output Guardrails:** `schemas.py` enforces regex patterns (`line_id`, `book_number`), bounds (`question` $\le 10,000$ chars, `history` $\le 6$ turns), and strict `Literal` modes. `_safe_filename()` sanitizes uploaded filenames to prevent path traversal. Server-side citation filtering drops ungrounded chunk IDs, and the LLM system prompt instructs the model to treat chat history as untrusted context.
- **Remaining Risks:** No upload file-size limit is enforced on `POST /api/documents/upload` (memory/disk exhaustion risk on untrusted networks); no rate limiting is present; `pickle` is used for local `bm25.pkl` / `faiss_meta.pkl` persistence (safe only when `backend/dataset/index/` is trusted).

### Known Implementation Limitations
1. **`.csv` Extension Mismatch:** `.csv` is allowed by `config.SUPPORTED_EXTENSIONS` and `frontend/lib/api.ts`, but `backend/app/services/extraction.py` has no `.csv` branch and marks uploaded `.csv` files as `failed`.
2. **Logical Page Granularity:** `.htm`/`.html`, `.txt`, `.md`, and `.docx` files are extracted as a single logical page (`page_start=1, page_end=1`), making page citations coarse for long single-file texts unless `line_id`/`section_header` metadata is inspected.
3. **Host Tessdata Dependency:** `TESSERACT_LANGS` defaults to `eng+hin+mar`, which fails OCR on Hindi/Marathi scans unless `tesseract-ocr-hin` and `tesseract-ocr-mar` are installed on the host.
4. **Hardcoded Epic Scoping Filenames:** `_source_scope_document_ids()` matches specific filename prefixes (`mbh`, `mbh06.txt`, `ram_`, `ram2-`), which assumes standard corpus naming conventions.
5. **Unverified Live End-to-End LLM Quality:** In `backend/query_test_suite.json` (`rerun_started: 2026-12-02`), 12/26 queries passed source-title matching, 13/26 returned `NO_CITATIONS`, and 1/26 returned `WRONG_SOURCE`. Citation allow-listing guarantees cited IDs exist in the top-5 context, not semantic entailment.
6. **Frontend Build Config:** `frontend/next.config.mjs` sets `typescript.ignoreBuildErrors: true`, so `tsc --noEmit` should be run explicitly in CI.

---

## 14. Future Enhancements

- Add a `.csv` parser in `backend/app/services/extraction.py` (or remove `.csv` from `SUPPORTED_EXTENSIONS`).
- Add chunk-level or verse-level citation anchors in UI `SourceCard`s (exposing `line_id` and `section_header` alongside `page_start`).
- Add upload size limits and API rate limiting; optionally require authentication for document and query APIs before exposing the service to untrusted networks.
- Replace `rank_bm25` full-corpus rebuilds with an incremental inverted index (e.g., SQLite FTS5 or Tantivy/BM25S) and optionally switch FAISS to `IndexIVFFlat`/`HNSW` as the corpus scales past 1M+ chunks.
- Add adaptive thresholding (e.g., Sauvola) for degraded palm-leaf/manuscript scans.

---

## 15. Contribution Guidelines

1. Never commit runtime data (`backend/dataset/`), secrets (`backend/.env`), or virtual environments (`.venv/`).
2. Keep `backend/app/config.py` as the single source of truth for paths and hyperparameters.
3. Run backend tests with an isolated `ITIHASA_DATASET_DIR`, run `pytest` on `tests/test_evaluation_scripts.py`, and run `tsc --noEmit` in `frontend/` before submitting changes.

## 16. License

This project is developed for academic and educational research purposes (VIT 3rd Semester EDI Project). No explicit open-source `LICENSE` file is currently present in the repository.

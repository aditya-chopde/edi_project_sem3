# System Architecture, API Reference & Database Design

This document reconstructs the runtime architecture, module responsibilities, data flows, REST API contract, and SQLite database schema directly from the **Itihasa AI** source code.

---

## 1. High-Level System Architecture

Itihasa AI is a decoupled two-tier retrieval-augmented generation (RAG) application:

- **Frontend (`frontend/`):** A Next.js 16 (React 19, TypeScript) client-rendered web application running on port `3000` by default. It persists conversation history, LLM mode selection, and UI themes in browser `localStorage`, and communicates with the backend via HTTP JSON and `multipart/form-data` requests.
- **Backend (`backend/`):** A FastAPI ASGI service running on port `8000` by default. It coordinates asynchronous document ingestion via bounded Python worker threads, persists relational metadata and chunks in SQLite, maintains exact dense (FAISS `IndexFlatIP`) and sparse (BM25Okapi) search indexes in memory and on disk, reranks candidates with a cross-encoder (`BAAI/bge-reranker-v2-m3`), and generates citation-grounded answers using local Ollama and/or Google Gemini.

```mermaid
flowchart TB
    subgraph Client["Browser Client (Next.js / React — Port 3000)"]
        UI["Workspace, Archive, Research & Landing Pages"]
        LS["localStorage (Conversations, LLM Mode, Theme)"]
        API_CLIENT["Fetch API Client (frontend/lib/api.ts)"]
        UI <--> LS
        UI --> API_CLIENT
    end

    subgraph Backend["FastAPI Backend (Port 8000)"]
        direction TB
        CORS["CORSMiddleware"]
        ROUTERS["Routers: documents.py | query.py | api_test.py | main.py"]
        
        subgraph Ingestion["Bounded Ingestion & Indexing Workers"]
            IQ["Ingestion Queue (max=32, 1 thread)"]
            EXT["extraction.py (PyMuPDF, Otsu+Tesseract OCR, HTML, DOCX, EPUB)"]
            CHK["chunking.py & metadata.py (tiktoken 512/90 + Sanskrit IDs)"]
            EMB["embeddings.py (multilingual-e5-base, batch=32)"]
            EXP["exports.py (doc_<id>_chunks.jsonl)"]
            IDXQ["Indexing Queue (max=32, 250ms / 16-doc coalescing)"]
            IQ --> EXT --> CHK --> EMB --> EXP --> IDXQ
        end

        subgraph Retrieval["Hybrid RAG Query Pipeline (retrieval.py)"]
            LANG["Language & Sanskrit Scope Detection"]
            RW["Sanskrit Query Rewriter (Conditional)"]
            DENSE["FAISS IndexFlatIP Search (top 30)"]
            SPARSE["BM25Okapi Search (top 30)"]
            RRF["Reciprocal Rank Fusion (k=60, top 10)"]
            RR["Cross-Encoder Reranker (bge-reranker-v2-m3, top 5)"]
            GEN["LLM Answer Generator + Citation Allow-List"]
            LANG --> RW --> DENSE & SPARSE --> RRF --> RR --> GEN
        end

        CORS --> ROUTERS
        ROUTERS --> IQ
        ROUTERS --> LANG
    end

    subgraph Storage["Local Storage (backend/dataset/)"]
        SQLITE[("SQLite: itihasa.db")]
        RAW["raw/{doc_id}/"]
        PROC["processed/*.jsonl"]
        IDX["index/ (faiss.index, faiss_meta.pkl, bm25.pkl)"]
        MODELS["models/ (HuggingFace Cache)"]
    end

    subgraph External["LLM Inference Services"]
        OLLAMA["Local Ollama (/api/chat)"]
        GEMINI["Google Gemini API (google-genai)"]
    end

    API_CLIENT <-->|"HTTP + JSON / Multipart"| CORS
    ROUTERS <--> SQLITE
    ROUTERS --> RAW
    CHK --> SQLITE
    EXP --> PROC
    IDXQ <--> IDX
    EMB & RR --> MODELS
    RW & GEN <--> OLLAMA
    RW & GEN <--> GEMINI
```

---

## 2. Module Responsibilities

### Backend (`backend/app/`)

| Module | Responsibility | Key Symbols |
|---|---|---|
| `main.py` | FastAPI initialization, CORS middleware, `lifespan` startup/shutdown (directory creation, SQLite migrations, index loading, interrupted job recovery, worker shutdown), `/`, `/health`. | `lifespan`, `app`, `home`, `health` |
| `config.py` | Loads `backend/.env`; resolves `DATASET_DIR` and all runtime hyperparameters, model IDs, queue bounds, and validation checks. | `DATASET_DIR`, `CHUNK_SIZE`, `EMBEDDING_MODEL`, `RERANKER_MODEL` |
| `database.py` | Configures SQLite engine (`check_same_thread=False`), executes idempotent startup schema migrations and index creation, yields sessions. | `engine`, `create_db_and_tables`, `get_session` |
| `models.py` | SQLModel ORM definitions for `Document` and `Chunk` with cascading delete relationship. | `Document`, `Chunk` |
| `schemas.py` | Pydantic v2 validation schemas for document output, bounded query requests/filters, citations, and retrieval diagnostics. | `DocumentOut`, `QueryRequest`, `QueryResponse`, `RetrievalDiagnostics` |
| `routers/documents.py` | Upload streaming + SHA-256 deduplication + legacy hash backfill, listing, status polling, and deletion with full index rebuild. | `upload_document`, `list_documents`, `get_document`, `delete_document` |
| `routers/query.py` | Query API endpoint wrapping `retrieval.answer_query` and mapping `RuntimeError` to HTTP `502`. | `query` |
| `routers/api_test.py` | Serves an unauthenticated HTML/JS testing page (`GET /api-test`, excluded from OpenAPI schema). | `api_test_page` |
| `services/device.py` | Hardware accelerator auto-detection (`cuda` → `xpu` → `mps` → `cpu`) and explicit device validation. | `resolve_device` |
| `services/extraction.py` | Format-specific page-aware text extraction; 300 DPI PDF rasterization + Otsu preprocessing + bounded parallel Tesseract OCR. | `extract_document`, `_preprocess_for_ocr`, `PageText` |
| `services/metadata.py` | Extracts structural Sanskrit verse/line IDs (`01001065a`), `book_number`, `parvan`, markdown/tilde `section_header`, and formats contextual embedding prefixes. | `extract_chunk_metadata`, `build_embedding_text`, `section_header_for_line` |
| `services/chunking.py` | Page-local structural splitting preserving section headers and line-ID records within 512-token (`cl100k_base`) bounds and 90-token overlap. | `chunk_pages`, `_split_page`, `TextChunk` |
| `services/embeddings.py` | Thread-safe lazy loader for `SentenceTransformer`; batched L2-normalized encoding with `passage: ` and `query: ` prefixes. | `embed_passages`, `embed_queries`, `embed_query` |
| `services/exports.py` | Atomic write of per-document chunk metadata and text to `doc_<id>_chunks.jsonl`. | `export_chunks` |
| `services/indexes.py` | Manages in-memory & persisted FAISS `IndexFlatIP` and `BM25Okapi` indexes, Devanagari-to-IAST transliteration, Sanskrit-aware sparse tokenization, filtered dense/sparse search, and RRF. | `load_indexes`, `add_document_batch`, `rebuild_all`, `search_dense_many`, `search_sparse`, `reciprocal_rank_fusion`, `devanagari_to_iast` |
| `services/indexing.py` | Bounded worker (`maxsize=32`) coalescing ready documents (up to `250 ms` or `16` docs) for batched FAISS add and single BM25 rebuild per batch. | `queue_index_update`, `stop_indexing_worker` |
| `services/ingestion_queue.py` | Bounded single-worker ingestion queue (`maxsize=32`), startup recovery of interrupted jobs, and graceful shutdown drain. | `queue_document_ingestion`, `recover_interrupted_ingestions`, `stop_ingestion_worker` |
| `services/ingest.py` | End-to-end document ingestion state machine (`extracting` → `chunking` → `embedding` → `indexing` → `indexed`/`failed`), stage timing, and RSS logging. | `ingest_document` |
| `services/reranking.py` | Thread-safe lazy loader and inference lock for `CrossEncoder` (`BAAI/bge-reranker-v2-m3`). | `rerank` |
| `services/retrieval.py` | Query orchestration: language detection, follow-up query contextualization, epic source scoping, Gita narrator heuristic, conditional Sanskrit rewrite, hybrid search, RRF, reranking, and citation allow-listing. | `answer_query` |
| `services/llm.py` | Dual-provider LLM interface (`ollama`, `gemini`, `ollama_fallback`), strict JSON parsing, Gemini exponential backoff retry, and abstention/uncited fallback detection. | `generate_answer`, `rewrite_query_for_sanskrit` |

### Frontend (`frontend/`)

| File | Responsibility |
|---|---|
| `app/layout.tsx` | Root HTML shell, inline pre-hydration theme initialization script, `ThemeProvider`, and conditional Vercel `<Analytics />`. |
| `app/page.tsx` | Landing page that queries `GET /health` and `GET /api/documents` on mount to display live archive statistics. |
| `app/workspace/page.tsx` | Main SPA workspace containing `Sidebar`, `ChatComposer` (with file attachment & language/LLM controls), `MessageItem` + `SourceCard` citations, `ArchiveView` (upload/search/delete), `ResearchView` (live health metrics), and `SettingsView` (theme, LLM mode, clear localStorage). |
| `app/auth/sign-in/page.tsx` & `sign-up/page.tsx` | Placeholder auth routes stating authentication is not connected and linking to `/workspace` in testing mode. |
| `components/chat-markdown.tsx` | Custom Markdown renderer supporting inline `[source:...]` / `[chunk_db_id=...]` citation scroll triggers. |
| `components/theme-provider.tsx` & `theme-toggle.tsx` | Light/dark theme state synchronized with `localStorage` (`itihasa-theme`) and `prefers-color-scheme`. |
| `lib/api.ts` | Typed Fetch API wrapper (`api.listDocuments`, `getDocument`, `uploadDocument`, `deleteDocument`, `query`, `health`) and `ApiError`. |

---

## 3. Application Component & Data Flow Diagrams

### Document Ingestion & Indexing Pipeline

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant UI as Next.js Frontend
    participant API as FastAPI (documents.py)
    participant DB as SQLite (itihasa.db)
    participant IQ as Ingestion Worker (ingestion_queue.py)
    participant ING as ingest.py
    participant IDXQ as Indexing Worker (indexing.py)
    participant IDX as indexes.py (FAISS + BM25)

    User->>UI: Select file & submit upload / chat attachment
    UI->>API: POST /api/documents/upload (multipart/form-data)
    API->>API: Validate extension & compute streaming SHA-256
    API->>DB: Query content_sha256 (+ lazy legacy backfill)
    alt Duplicate SHA-256 found
        API-->>UI: 202 Accepted (existing DocumentOut)
    else New document
        API->>DB: Insert Document (status="pending")
        API->>API: Save bytes to dataset/raw/<doc_id>/<filename>
        API-->>IQ: BackgroundTasks -> queue_document_ingestion()
        API-->>UI: 202 Accepted (DocumentOut, status="pending")
    end

    loop Every 2000ms (when attached to chat query)
        UI->>API: GET /api/documents/{document_id}
        API->>DB: Fetch Document status & progress_percent
        API-->>UI: DocumentOut
    end

    IQ->>ING: ingest_document(document_id, raw_path)
    ING->>DB: status="extracting" (0-25%)
    ING->>ING: extraction.extract_document() [PyMuPDF / Otsu+OCR / HTML / DOCX / EPUB]
    ING->>DB: status="chunking" (25-40%)
    ING->>ING: chunking.chunk_pages() [tiktoken 512/90 + metadata]
    ING->>DB: status="embedding" (40-85%)
    ING->>ING: embeddings.embed_passages() [multilingual-e5-base, batch=32]
    ING->>DB: status="indexing" (86%), replace old Chunks, batch insert & commit
    ING->>ING: exports.export_chunks() -> processed/doc_{id}_chunks.jsonl (92%)
    ING->>IDXQ: queue_index_update(doc_id, chunks, vectors).result()
    IDXQ->>IDXQ: Coalesce up to 250ms or 16 documents
    IDXQ->>IDX: add_document_batch() -> FAISS add + persist, BM25 rebuild + persist
    IDXQ-->>ING: Future resolved (True)
    ING->>DB: status="indexed", progress_percent=100
```

### Query & Cross-Lingual RAG Lifecycle

```mermaid
flowchart TD
    Q["POST /api/query (question, answer_language, history, llm_mode, filters)"] --> LANG["_detect_language(question) -> en | hi | mr | sa"]
    LANG --> CTX{"Follow-up pronoun/phrase\n& history present?"}
    CTX -- Yes --> CTX_Q["Build contextual_retrieval_query (last 4 turns)"]
    CTX -- No --> SCOPE
    CTX_Q --> SCOPE["_source_scope_document_ids() (Gita / Ramayana / Mahabharata)"]

    SCOPE --> GITA{"Asks who narrates Gita\nto Dhritarashtra?"}
    GITA -- Yes --> GITA_EV["Direct SQLite lookup: धृतराष्ट्र उवाच + संजय उवाच\n-> Cross-encoder rerank -> LLM -> Return"]
    GITA -- No --> SA_CHECK{"Input language == Sanskrit?"}

    SA_CHECK -- Yes --> SA_RW["rewrite_query_for_sanskrit() + devanagari_to_iast()"]
    SA_CHECK -- No --> FILT
    SA_RW --> FILT["Apply SQL metadata filters + source_document_ids -> allowed_ids"]

    FILT --> SEARCH1["search_dense_many(top_k=30) + search_sparse(top_k=30)"]
    SEARCH1 --> SHARED{"Non-Sanskrit AND <2 shared hits\nAND structured Sanskrit corpus?"}
    SHARED -- Yes --> COND_RW["Conditional rewrite_query_for_sanskrit() -> Re-search dense & sparse"]
    SHARED -- No --> RRF
    COND_RW --> RRF["Reciprocal Rank Fusion (k=60) -> Top 10 chunks"]

    RRF --> RERANK["Cross-Encoder Rerank (BAAI/bge-reranker-v2-m3) -> Top 5 chunks"]
    RERANK --> EMPTY{"Any chunks\nretrieved?"}
    EMPTY -- No --> NO_EV["Return localized _NO_EVIDENCE message (skip LLM)"]
    EMPTY -- Yes --> LLM["generate_answer() [ollama | gemini | ollama_fallback]"]
    LLM --> ALLOW["Filter cited_chunk_ids against top-5 context IDs"]
    ALLOW --> RESP["Return QueryResponse (answer, citations, used_chunk_ids, retrieval diagnostics)"]
```

### Lifecycle, Startup Recovery & Error Handling

1. **Startup Sequence (`app/main.py:lifespan`):**
   - Creates `DATASET_DIR`, `RAW_DIR`, `PROCESSED_DIR`, `INDEX_DIR`, and `MODEL_CACHE_DIR`.
   - Calls `create_db_and_tables()` to create tables and apply idempotent column/index migrations.
   - Calls `load_indexes(session)` to load `faiss.index` / `faiss_meta.pkl` and `bm25.pkl`. If `embedding_model` changed, vectors are missing, or pickle/tokenizer versions mismatch (`tokenizer_version != 3`), it repairs or rebuilds the indexes before accepting requests.
   - Calls `recover_interrupted_ingestions()`:
     - Documents stuck in `indexing` whose `Chunk` count already matches `num_chunks` are finalized by regenerating JSONL and marking `status="indexed"`.
     - Other interrupted documents (`pending`, `extracting`, `chunking`, `embedding`, or incomplete `indexing`) with an existing raw file are reset to `pending` and re-queued.
     - Interrupted documents missing their raw file are marked `failed`.
2. **Graceful Shutdown:** Calls `stop_ingestion_worker()` then `stop_indexing_worker()`, placing `None` sentinels into the queues and joining the non-daemon worker threads so in-flight items drain cleanly.
3. **Error Handling:**
   - Ingestion exceptions in `ingest_document()` catch `Exception`, log the traceback, and commit `status="failed"` with `error=message[:500]`.
   - Query-time `RuntimeError` from LLM providers is caught in `backend/app/routers/query.py` and converted to HTTP `502 Bad Gateway`.
   - Sanskrit rewrite failures in `retrieval.py` are logged as warnings and gracefully degrade to searching with the original query.

---

## 4. API Documentation

Base URL (default): `http://localhost:8000` · OpenAPI Swagger UI: `GET /docs`

### System & Testing Endpoints

| Method | Endpoint | Auth | Purpose | Response Schema |
|---|---|---|---|---|
| `GET` | `/` | None | Service welcome status | `HomeResponse`: `{"status": "ok", "message": "Welcome to the Itihasa AI API"}` |
| `GET` | `/health` | None | Live index health counts | `HealthResponse`: `{"status": "ok", "dense_vectors": int, "sparse_docs": int}` |
| `GET` | `/api-test` | None | HTML/JS API testing page (`include_in_schema=False`) | `text/html` |

### Authentication & Chat Module

The frontend account flow uses username/password credentials with 3–32 character usernames
and 8–128 character passwords. Passwords are stored as salted scrypt hashes. Successful
registration and login issue bearer tokens; SQLite stores only token digests, and tokens
expire after 30 days. Authenticated chat endpoints scope every read, update, and delete to
the current account.

| Method | Endpoint | Auth | Purpose |
|---|---|---|---|
| `POST` | `/api/auth/register` | None | Create an account and return a bearer token |
| `POST` | `/api/auth/login` | None | Authenticate and return a bearer token |
| `GET` | `/api/auth/me` | Bearer | Return current account |
| `POST` | `/api/auth/logout` | Bearer | Revoke current token |
| `GET` | `/api/chats` | Bearer | List current account's conversations |
| `PUT` | `/api/chats/{conversation_id}` | Bearer | Create or update an owned conversation |
| `DELETE` | `/api/chats/{conversation_id}` | Bearer | Delete an owned conversation |
| `DELETE` | `/api/chats` | Bearer | Delete all current account conversations |

Existing browser-local chat history is not migrated automatically. Document management,
query, health, and API tester endpoints remain unauthenticated.

### Document Management Module (`/api/documents`)

#### `POST /api/documents/upload`
- **Purpose:** Upload a document for asynchronous ingestion, with streaming SHA-256 content deduplication.
- **Content-Type:** `multipart/form-data`
- **Parameters:**
  - `file` (`UploadFile`, required): Supported extensions: `.pdf`, `.png`, `.jpg`, `.jpeg`, `.tiff`, `.tif`, `.bmp`, `.txt`, `.md`, `.htm`, `.html`, `.docx`, `.epub`, `.csv` *(see note in [TECH_STACK.md](TECH_STACK.md) regarding `.csv` extraction)*.
  - `title` (`Form`, optional): Defaults to sanitized filename stem.
  - `language` (`Form`, optional): Defaults to `"unknown"`.
  - `historical_period` (`Form`, optional)
  - `source_url` (`Form`, optional)
- **Success Response (`202 Accepted`):** `DocumentOut` JSON object. If SHA-256 matches an existing document (including concurrently inserted documents via `IntegrityError` handling), returns the existing `DocumentOut` without re-ingesting.
- **Error Responses:**
  - `415 Unsupported Media Type`: File extension not in `SUPPORTED_EXTENSIONS`.
  - If an `OSError` occurs while saving/moving the file, returns `202` with `status: "failed"` and `error` populated.

#### `GET /api/documents`
- **Purpose:** List all documents ordered by `created_at DESC`.
- **Response (`200 OK`):** `list[DocumentOut]`.

#### `GET /api/documents/{document_id}`
- **Purpose:** Poll ingestion status, stage progress percentage (`0`–`100`), chunk/page counts, or failure details.
- **Path Parameter:** `document_id: str`
- **Response (`200 OK`):** `DocumentOut`.
- **Error Response (`404 Not Found`):** `{"detail": "Document not found"}`.

#### `DELETE /api/documents/{document_id}`
- **Purpose:** Delete a document, cascade-delete its chunks, remove its raw directory and processed `.jsonl` file, and synchronously rebuild FAISS and BM25 indexes via `rebuild_all()`.
- **Path Parameter:** `document_id: str`
- **Response (`204 No Content`):** Empty body.
- **Error Response (`404 Not Found`):** `{"detail": "Document not found"}`.

### Query & RAG Module (`/api`)

#### `POST /api/query`
- **Purpose:** Execute cross-lingual hybrid retrieval, reranking, and citation-grounded answer generation.
- **Request Body (`QueryRequest`):**
  ```json
  {
    "question": "string (1..10000 chars, required)",
    "answer_language": "string | null (max 64 chars, optional)",
    "history": [
      {
        "role": "user | assistant",
        "content": "string (1..2000 chars)",
        "source_chunk_ids": [123]
      }
    ],
    "llm_mode": "ollama_fallback | gemini | ollama",
    "book_number": "string matching ^\\d{2}$ | null",
    "parvan": "integer (0..99) | null",
    "line_id": "string matching ^\\d{8}[A-Za-z]$ | null",
    "section_header": "string (max 256 chars) | null"
  }
  ```
  - `history` is bounded to at most `6` turns (`max_length=6`), and retrieval uses at most the last `6` turns when a follow-up reference is detected.
  - Assistant turns may include up to `8` previously cited chunk IDs. For follow-ups, these IDs are reloaded from the database as retrieval candidates; chat text is context only, not historical evidence.
- **Response (`200 OK`, `QueryResponse`):**
  ```json
  {
    "answer": "string",
    "answer_language": "English | Hindi | Marathi | Sanskrit | ...",
    "citations": [
      {
        "chunk_db_id": 123,
        "document_id": "uuid-string",
        "title": "Document Title",
        "page_start": 1,
        "page_end": 1,
        "excerpt": "First 500 characters of chunk.text"
      }
    ],
    "used_chunk_ids": [123],
    "retrieval": {
      "dense_hits": [123, 456],
      "sparse_hits": [123, 789],
      "fused": [{ "chunk_id": 123, "score": 0.0327 }],
      "reranked": [{ "chunk_id": 123, "score": 0.91 }],
      "chunk_ids": [123]
    }
  }
  ```
- **Error Responses:**
  - `422 Unprocessable Entity`: Pydantic validation failure (e.g., invalid `line_id` regex, `history` > 6, invalid `llm_mode`).
  - `502 Bad Gateway`: `RuntimeError` raised during LLM generation (e.g., missing `GEMINI_API_KEY`, Ollama unreachable in `ollama` mode, or persistent Gemini failure).

---

## 5. Database Design

The active database (`backend/dataset/itihasa.db`) uses SQLite managed via SQLModel (`backend/app/models.py` and `backend/app/database.py`).

### Entity-Relationship Diagram

```mermaid
erDiagram
    USER ||--o{ AUTH_TOKEN : "has sessions"
    USER ||--o{ CHAT_CONVERSATION : "owns"
    DOCUMENT ||--o{ CHUNK : "has many (cascade delete-orphan)"

    USER {
        varchar id PK "UUID string"
        varchar username UK "Case-insensitive, 3..32 characters"
        varchar password_hash "Salted scrypt hash"
        datetime created_at
    }

    AUTH_TOKEN {
        varchar token_hash PK "SHA-256 bearer-token digest"
        varchar user_id FK
        integer expires_at "Unix timestamp"
    }

    CHAT_CONVERSATION {
        varchar id PK
        varchar user_id FK
        varchar title
        boolean pinned
        boolean saved
        integer timestamp
        json messages
    }

    DOCUMENT {
        varchar id PK "UUID string"
        varchar title
        varchar filename
        varchar file_type "e.g. .pdf, .htm, .txt"
        varchar content_sha256 "Nullable, unique partial index"
        varchar language
        varchar historical_period "Nullable"
        varchar source_url "Nullable"
        varchar status "pending|extracting|chunking|embedding|indexing|indexed|failed"
        integer progress_percent "0..100"
        varchar progress_detail "Nullable"
        varchar error "Nullable, truncated to 500 chars"
        integer num_pages
        integer num_chunks
        datetime created_at "UTC timestamp"
    }

    CHUNK {
        integer id PK "Auto-increment integer"
        varchar document_id FK "References document.id"
        integer chunk_index "0-based per-document sequence"
        text text "Original extracted chunk text"
        integer page_start
        integer page_end
        varchar language
        varchar book_number "Nullable, 2-digit prefix of line_id"
        integer parvan "Nullable, int(book_number)"
        varchar line_id "Nullable, e.g. 01001065a"
        json line_ids "NOT NULL DEFAULT '[]'"
        text section_header "Nullable, Markdown/tilde header"
    }
```

### Indexes & Constraints

Verified directly against `sqlite_master` in `backend/dataset/itihasa.db`:

| Table | Index / Constraint | Definition | Purpose |
|---|---|---|---|
| `document` | Primary Key (`id`) + `ix_document_id` | `PRIMARY KEY (id)` | Fast document lookup by UUID |
| `document` | `ix_document_status` | `ON document (status)` | Polling and startup recovery queries |
| `document` | `ix_document_created_at` | `ON document (created_at)` | Chronological listing (`ORDER BY created_at DESC`) |
| `document` | `uq_document_content_sha256` | `UNIQUE ON document(content_sha256) WHERE content_sha256 IS NOT NULL` | Atomic byte-level deduplication allowing legacy `NULL` rows |
| `chunk` | Primary Key (`id`) | `PRIMARY KEY (id)` | Aligns with FAISS `chunk_ids`, BM25 `chunk_ids`, and LLM citations |
| `chunk` | Foreign Key (`document_id`) + `ix_chunk_document_id` | `ON chunk (document_id)` | Cascade deletes & source-scoped queries |
| `chunk` | `ix_chunk_book_number` | `ON chunk (book_number)` | Exact `book_number` metadata filter |
| `chunk` | `ix_chunk_parvan` | `ON chunk (parvan)` | Exact `parvan` metadata filter |
| `chunk` | `ix_chunk_line_id` | `ON chunk (line_id)` | Exact `line_id` metadata filter |
| `chunk` | `ix_chunk_section_header` | `ON chunk (section_header)` | Exact `section_header` metadata filter |

### Observed Local Database Snapshot

- **Active DB (`backend/dataset/itihasa.db`):** ~261.8 MB (`261,758,976` bytes), **673** `document` rows (`672` `indexed`, `1` `failed`), **316,812** `chunk` rows.
- **Index Files (`backend/dataset/index/`):** `faiss.index` (~929 MB, `316,812` × 768-D float32 vectors), `faiss_meta.pkl` (~1.4 MB), `bm25.pkl` (~607 MB).

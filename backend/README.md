# Itihasa AI Backend

## Run

From `backend/`, install dependencies and start FastAPI:

```bash
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

The frontend provides **Sign up** and **Sign in** using a username and password. Usernames
must be 3–32 letters, digits, `.`, `_`, or `-`; passwords must be 8–128 characters. User
accounts, hashed tokens, and each user's conversations are stored in the active SQLite DB,
`backend/dataset/itihasa.db`. Chat API routes require a bearer token and prevent access to
other users' conversations. The frontend keeps the current token in browser `localStorage`;
logging out revokes it. Previous browser-only chats are not imported automatically.

The authentication feature does not currently restrict document upload/list/delete, query,
health, or API tester endpoints; those APIs remain public.

Choose the language-model pipeline in the frontend under **Settings → Language model**:
Gemini only, Ollama only, or Ollama with Gemini fallback. The selection is saved in that
browser and applies to answers and Sanskrit query rewriting. Gemini modes require
`GEMINI_API_KEY`; Ollama modes require the local Ollama service. Ollama with Gemini
fallback is the default and preserves the previous behavior. Set `OLLAMA_BASE_URL`,
`OLLAMA_MODEL`, and `OLLAMA_TIMEOUT_SECONDS` in `backend/.env` to change Ollama's
endpoint, model, and request timeout. Requests time out after 30 seconds by default.
Ollama keeps the model warm for 15 minutes by default
(`ITIHASA_OLLAMA_KEEP_ALIVE`) and limits each response to 160 generated tokens
(`ITIHASA_OLLAMA_NUM_PREDICT`) to reduce cold-start and long-answer latency. The reranker
uses a 512-token input limit by default (`ITIHASA_RERANKER_MAX_LENGTH`). On CPU, generation
uses eight Ollama threads by default (`ITIHASA_OLLAMA_NUM_THREAD`). Data, uploads,
processed chunks, indexes, SQLite, and the model cache are stored under
`backend/dataset/` by default. `ITIHASA_DATASET_DIR` overrides that location.
Scanned PDFs and image uploads require the Tesseract executable and the language packs
selected by `TESSERACT_LANGS` (default `eng+hin+mar`). Set `ITIHASA_OCR_WORKERS` to cap
parallel OCR tasks (default `2`).

## Current corpus snapshot

As of 2026-12-02, the local database contains 649 source documents: 648 indexed and
1 failed. The health endpoint reports 316,568 dense vectors and 316,568 sparse-index
entries; status is `ok`. The failed document is the previously reported Poetry upload
(`kedvratu.htm`); the completed Rellit upload had no request failures.

- Mahabharata: 18 text files (`MBh01.txt` through `MBh18.txt`)
- Ramayana: 14 HTML files
- Bhagavata Purana: 14 HTML files
- Brahma Purana: 3 HTML files
- Harivamsa: 1 HTML text
- Bhagavadgita with four commentaries: 1 HTML file
- Narayaniya section of the Mahabharata: 1 HTML file
- Katha Upanishad: 1 HTML file
- Isha Upanishad: 1 HTML file
- Chandogya Upanishad: 1 HTML file
- Brihadaranyaka Upanishad: 1 HTML file

The `1_veda/` folder contains 110 HTML source files across `1_sam/`, `2_bra/`,
`3_ara/`, `4_upa/`, and `5_vedang/`. All 110 were submitted successfully and indexed.
Four Upanishads already in the corpus were reused through content-hash deduplication.

The `4_rellit/` folder contains 395 HTML files across `buddh/`, `jaina/`, `saiva/`,
and `vaisn/`. All 395 were submitted successfully on 2026-12-02 with no request
failures. Content-hash deduplication reused files already present in the corpus. All
accepted Rellit documents are indexed.

The `5_poetry/` folder contains 226 HTML files. Its upload is paused at 66 of 226 files.
A mistaken `2_epic/` upload was stopped
after 28 requests; 26 additional records had entered the database and are included in
the current total. The one failed record is `kedvratu.htm` from `5_poetry/`; its index
metadata write was denied during restart recovery.

The database, uploaded originals, indexes, and model cache are local runtime data under
`backend/dataset/` and are intentionally excluded from Git. Source files are in the
repository's top-level `dataset/` directory.

## Ingestion and indexing

Uploads pass through a single bounded ingestion worker, then page-aware extraction and
structural chunking, batched embedding, a database/JSONL write, and a single indexing worker. The
ingestion queue holds at most 32 pending documents. PDF pages needing OCR use a bounded
shared worker pool; page order and progress callbacks are preserved. The index worker
coalesces ready documents for up to 250 ms (maximum 16 documents per batch), adds their
vectors together, and rebuilds BM25 once per batch. Its queue is bounded to 32 pending
documents.
`rank_bm25` does not expose a supported incremental-add API, so BM25 still needs a corpus
rebuild after each completed batch. Persisted BM25 state is loaded on restart when its
chunk IDs match the database; older or mismatched state is rebuilt. At startup, interrupted
uploads with raw files are requeued. If a document's chunks were committed before shutdown,
startup repairs the indexes, regenerates its JSONL export, and completes its status.

Uploads are SHA-256 hashed while streaming to disk. An identical upload returns the
existing document record; files with different bytes are ingested as new documents.
SQLite startup migration adds the nullable content hash and unique partial index. Existing
documents without a hash are backfilled lazily during duplicate checks when their raw file
is available.
The ingestion worker drains its queue during a graceful shutdown; after an abrupt stop,
startup rebuilds/validates indexes and requeues interrupted uploads when their raw files
are present.

Chunking stays page-local and uses `RecursiveCharacterTextSplitter` with the configured
hierarchical separators, `cl100k_base` token counting, a 512-token target, and 90-token
overlap by default. Markdown and tilde headings are propagated as metadata. Identifier-led
records are kept together when they fit; oversized records split recursively while keeping
the identifier attached to each resulting chunk. `book_number`, numeric `parvan`, exact
`line_id`/`line_ids`, and `section_header` are stored on each chunk and in processed JSONL.
Metadata is prepended for dense and sparse indexing while citations retain the original
extracted chunk text.

Explicit Sanskrit questions use the Sanskrit query rewriter. For English, Hindi, or
Marathi questions over structured Sanskrit sources, query rewriting is attempted only
when dense and sparse retrieval have fewer than two shared candidates. This avoids
adding a serial model call when the original-language query already retrieves matching
evidence. In fallback mode, unsupported-opening or uncited Ollama answers are retried
with Gemini when its API key is configured. Concise grounded answers are not retried just
for being short.
Dense embeddings for retrieval variants are generated in one batch; dense FAISS search uses
one batched search and applies metadata/source restrictions inside FAISS. Retrieval results
are fused with RRF (`k=60`) using the top 10 candidates, then reranked once. The top five
original source passages go to the selected answer model, which may translate them
into the selected answer language while staying grounded in those passages. Sparse BM25
selection uses partial top-k selection rather than sorting the full corpus. When a source
filter narrows retrieval, BM25 scores only eligible documents instead of the full corpus.
Optional exact metadata filters (`book_number`, `parvan`, `line_id`, and `section_header`)
can be included in `POST /api/query`. Reranker scores and final context chunk IDs are
included in retrieval diagnostics. Logs include query-rewrite, retrieval, reranking,
generation, and total response timings. Gemini 429 and temporary 5xx responses are retried
up to three attempts with short backoff delays.

The default dense model remains `intfloat/multilingual-e5-base` to reuse existing local
FAISS indexes and avoid blocking startup with a full-corpus model migration. Its
passage/query prefixes and vector normalization are retained. Legacy FAISS metadata without
a model field is treated as E5-base; a different configured model triggers a full one-time
re-embedding before startup completes. Model weights are cached under
`backend/dataset/models/`.
The dense embedder and reranker automatically choose an available PyTorch accelerator:
CUDA first (typically a dedicated NVIDIA GPU), then Intel XPU (supported Intel integrated
or discrete GPUs), then Apple MPS, and CPU if no supported GPU runtime is available.
Set `ITIHASA_EMBEDDING_DEVICE` or `ITIHASA_RERANKER_DEVICE` to `cpu`, `cuda`, `xpu`, or
`mps` to override auto-selection; an explicitly requested but unavailable device fails with
an actionable error. Intel integrated graphics require an Intel GPU-enabled PyTorch/XPU
runtime and compatible drivers; merely detecting Intel graphics in the operating system
does not make the installed PyTorch build able to run on it. Embedding and reranking are
inference operations, not model training.
The larger models increase
first-run download time, RAM use, and CPU query latency. Override
`ITIHASA_EMBEDDING_MODEL`, `ITIHASA_EMBEDDING_DEVICE`, `ITIHASA_RERANKER_MODEL`, or
`ITIHASA_RERANKER_DEVICE` in `backend/.env` if needed; changing the embedding model causes
another FAISS re-embedding and can delay backend startup for a large corpus.

```mermaid
flowchart LR
    U[Upload and SHA-256] --> D{Known content?}
    D -- yes --> E[Return existing document]
    D -- no --> X[Extract pages; OCR only where needed]
    X --> C[Page-local structural token chunks + metadata]
    C --> V[Multilingual E5-base; contextual batched embeddings]
    V --> P[Batch SQLite insert and JSONL export]
    P --> Q[Bounded indexing queue]
    Q --> F[One FAISS batch add and persist]
    Q --> B[One BM25 rebuild per ready batch]
    F --> R[Dense top 30]
    B --> S[BM25 top 30]
    R --> T[RRF top 10]
    S --> T
    T --> W[Cross-encoder rerank top 5]
```

The selected device for each model is logged when it loads. Stage, OCR, index
insertion/persistence, and total-ingestion durations are logged at
`INFO`, along with process peak RSS where the platform exposes it.

## Tests and benchmarks

Run regression tests from this directory:

```bash
python -m unittest discover -s tests -v
```

Run the database/index hot-path microbenchmark:

```bash
python scripts/benchmark_hot_paths.py --chunks 3000 --trials 3
```

Compare CPU embedding batch sizes using generated, non-sensitive text:

```bash
python scripts/benchmark_embedding_batches.py --passages 64 --trials 2 --batch-sizes 16 32 64
```

In the recorded synthetic database benchmark (3,000 chunks, three trials), insert plus
per-row refresh had a 0.548 s median; batch insert/flush measured 0.086 s (about 6.4x
faster for that database operation). BM25 tokenization plus construction measured 0.0069 s.
A 3,000-vector, 768-dimensional FAISS add and persistence measured 0.0024 s and 0.0027 s.
For 64 generated passages, embedding medians were 1.638 s at batch size 16, 1.407 s at
32, and 1.426 s at 64; the existing default of 32 was retained. These are synthetic
microbenchmarks, not end-to-end document-ingestion results; actual OCR and inference
timings depend on the documents and hardware.

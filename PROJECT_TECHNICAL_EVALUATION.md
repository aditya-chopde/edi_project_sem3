# Itihasa AI — Technical Project and Evaluation Report

**Purpose:** major-project presentation and technical review

**Measured snapshot:** 2 December 2026
**System:** local development deployment; corpus and performance numbers below are from this machine's current local snapshot unless explicitly labelled as synthetic benchmark results.

## 1. Project summary

Itihasa AI is a multilingual, retrieval-augmented question-answering application for Sanskrit-source historical and religious literature. It ingests documents, extracts text, stores document/chunk records in SQLite, indexes chunks for semantic and lexical search, reranks candidate passages, and asks a generative model to answer from those passages with citations.

The central validation principle is **evidence traceability**: a response should be supported by retrieved text and expose document/page citations. This is a design goal, not a guarantee that every response is correct. The current implementation checks that model-returned citation IDs belong to the retrieved context, but it does not independently prove that every sentence is entailed by its cited passage. See the evaluation results and limitations below.

## 2. Architecture and request flow

```text
Browser (Next.js / React)
   |  HTTP + JSON / multipart upload
   v
FastAPI API ─────── SQLite: documents and chunks
   |                         |
   | query                   | chunk IDs and metadata
   v                         v
Multilingual E5 query embedding ── FAISS dense search
Sanskrit query rewrite (Gemini) ─── BM25 lexical search
                                      |
                         Reciprocal Rank Fusion (RRF)
                                      |
                         BGE cross-encoder reranking
                                      |
                         top passages sent to Gemini
                                      |
                         answer + allow-listed citations
```

### Query-time sequence

1. The API accepts a question and optional answer language/source metadata filters.
2. If configured with a Gemini key, the backend asks Gemini to produce up to two compact Sanskrit retrieval queries (IAST/Devanagari). Failures fall back to the original question.
3. Each original/rewritten query searches the dense and sparse indexes. The implementation requests up to 30 candidates from each retriever.
4. Reciprocal Rank Fusion (RRF, `k=60`) combines the ranked lists and keeps up to 25 candidates.
5. `BAAI/bge-reranker-v2-m3` scores the fused passages against the query variants; the best five passages are sent to the answer model.
6. Gemini returns strict JSON with answer text and cited chunk IDs. The API filters cited IDs to the IDs actually supplied in the prompt and maps them to database documents and page ranges.

If there are no retrieved passages, the backend returns a no-evidence response without asking the answer model. The response also includes retrieval diagnostics (`dense_hits`, `sparse_hits`, `fused`, `reranked`, and final context chunk IDs), useful for debugging and evaluation.

### Ingestion sequence

Uploads are SHA-256 checked for duplicates, extracted by file type, split into page-local chunks, embedded in batches, stored in SQLite and processed JSONL, then added to FAISS and BM25. Supported formats include HTML/HTM, TXT/Markdown, PDF, images, DOCX, EPUB, and CSV. Text-based PDFs use direct extraction; pages with little extracted text can use Tesseract OCR. Ingestion and index queues are bounded, and work interrupted by a restart is recovered where source files remain available.

## 3. Technology stack and observed versions

| Layer | Technology | Observed local version / model |
|---|---|---|
| API | Python | 3.12.4 |
| API framework | FastAPI | 0.165.0 |
| ASGI server | Uvicorn | 0.55.0 |
| ORM / schema | SQLModel | 0.0.50 |
| Database | SQLite | Local file database |
| Dense vector search | FAISS CPU, `IndexFlatIP` | faiss-cpu 1.16.0; 768 dimensions |
| Sparse retrieval | `rank-bm25` / BM25Okapi | 0.2.2 |
| Embedding | Sentence Transformers | `intfloat/multilingual-e5-base` (768-D, normalized vectors) |
| Reranker | Sentence Transformers CrossEncoder | `BAAI/bge-reranker-v2-m3` |
| Chunking | LangChain text splitter + tiktoken | langchain-text-splitters 0.3.11; tiktoken 0.14.0 |
| Generative model | Google Gemini API | model selected by `GEMINI_MODEL`; code default is `gemini-3.5-flash-lite` |
| Web UI | Next.js / React | 16.4.6 / 19.3.1 |
| UI language | TypeScript | 5.7.3 |

Python versions above are observed in the project's `backend/venv`. `requirements.txt` uses version ranges rather than a fully pinned lock file, so a fresh install may resolve different patch/minor versions. The Gemini API key is stored in `backend/.env`; it is intentionally not included in this report or source control.

## 4. Data model and local corpus snapshot

The active runtime database is `backend/dataset/itihasa.db` (read-only snapshot check, approximately 261 MB). It has two application tables:

- **`document`**: ID, title, original filename/type, SHA-256 content hash, language, source URL/period metadata, ingestion status/progress/error, page and chunk counts, creation time.
- **`chunk`**: document foreign key, sequence number, extracted text, page start/end, language, and structural metadata such as book, parvan, line IDs, and section header.

| Corpus/index measure | Observed value |
|---|---:|
| Source document rows | 649 |
| Indexed documents | 648 |
| Failed documents | 1 |
| Chunk rows | 316,568 |
| Dense FAISS vectors | 316,568 |
| Sparse BM25 entries | 316,568 |
| Average chunks per indexed document | 488.5 |
| Largest document chunk count | 26,518 |
| FAISS index file | ~972 MB (768-D float vectors) |
| BM25 pickle | ~635 MB |

The indexed material includes the Mahabharata, Ramayana, Puranas, Bhagavad Gita/commentaries, Upanishads, Vedic texts, and Buddhist, Jaina, Saiva, Vaisnava and poetry collections. The backend README records all 110 Veda files and 395 Rellit files as submitted/indexed (with content-hash deduplication). The poetry upload was paused at 66 of 226 files; the database snapshot has one failed document, recorded in the backend README as `kedvratu.htm`. The corpus is therefore substantial but not a complete collection of every source folder.

### Chunk and index details

- Default chunk target: **512 tokens**, with **90-token overlap**.
- Token counting: `cl100k_base`; recursive structural separators; chunks do not cross extracted page boundaries.
- Embedding text includes available structural metadata to improve retrieval; the stored/cited excerpt remains the original extracted chunk.
- E5 query and passage prefixes are used; vectors are normalized. FAISS `IndexFlatIP` performs exact inner-product search. With normalized vectors this is equivalent to cosine-similarity ranking. It is a flat exact index, not an approximate nearest-neighbour index.
- BM25 tokenization preserves Unicode letters and combining marks and includes normalization/transliteration handling for Sanskrit/Devanagari.
- FAISS metadata records chunk IDs/model; the persisted BM25 state records its chunk IDs/tokenizer version. Startup checks consistency and rebuilds or repairs stale indexes.

**Citation location caveat:** the `page_start`/`page_end` fields are page-level source locations. HTML and plain-text inputs are currently extracted as a single logical page, so those citations commonly identify page 1 rather than a canonical verse/paragraph. Structural line/section metadata is preserved when extraction can detect it, but coverage is not uniform across all uploads.

## 5. What “accurate” means here

The application uses retrieval-augmented generation (RAG); it does not fine-tune a language model on this corpus. The answer model receives selected passages and instructions to answer only from that evidence, state when evidence is insufficient, and cite chunk IDs.

There are three distinct correctness questions:

1. **Retrieval correctness:** did the search return the relevant source passage?
2. **Answer faithfulness:** are the answer's factual claims supported by those passages?
3. **Citation correctness:** does each citation point to the passage that supports its associated claim?

The current API provides evidence excerpts, source titles, page ranges, and diagnostics to make these checks possible. It also discards model-cited chunk IDs that were not among the top five prompt passages. This prevents a fabricated/out-of-context chunk ID from becoming an API citation. It does **not** validate semantic entailment, claim-to-citation alignment, or translation fidelity. Therefore, a citation is an audit trail, not an automatic certificate of truth.

## 6. Evaluation already performed

### Live 26-query API evaluation

The test file `backend/query_test_suite.json` contains 26 representative questions across Mahabharata/Gita, Ramayana, Puranas, Upanishads, Veda, Buddhist, Jaina, Saiva and poetry sources, with English, Hindi, Marathi and Sanskrit examples. On **2 December 2026**, all 26 requests completed with HTTP 200 after the Gemini key was updated.

| Suite outcome | Count | Share of 26 | Meaning |
|---|---:|---:|---|
| Expected source cited (`PASS`) | 12 | 46.2% | Citation title matched the test's expected source-title fragment |
| No citations (`NO_CITATIONS`) | 13 | 50.0% | API succeeded, but response contained no citation |
| Unexpected source (`WRONG_SOURCE`) | 1 | 3.8% | Citation did not match the expected source for that question |
| HTTP errors | 0 | 0% | No API/Gemini error in this completed rerun |

The `PASS` label is a **source-match check only**. It does not mean a human has verified every answer fact. Likewise, `NO_CITATIONS` is not automatically a hallucination: it can represent an appropriate abstention or a retrieval miss. The suite does not yet distinguish those cases with human labels. Overall, the current run demonstrates stable API completion with the new key, but it does **not** demonstrate adequate answer accuracy: half the test cases had no citations and one selected a wrong source.

Examples from the run:

- Several cross-language Gita and Sanskrit Ramayana questions retrieved expected sources.
- The Katha and Brihadaranyaka Upanishad, Kausika Sutra, Kosambakavastu, Nagaropama Sutra, Vasudharadharani and Kavyadarsa examples matched expected source titles.
- Questions on the English Ramayana, Mahabharata dice game, several Puranas, Isha/Chandogya Upanishads, Samaveda/Atharvaveda, Abhisamayalamkara and Shivamahimna returned no citations in this run.
- The Hanuman/Sita question cited Ramayana files outside the expected Sundarakanda source.

### Query latency observed in this run

| Measure | Result |
|---|---:|
| Number of live queries | 26 |
| Total elapsed API-call time | 1,801.23 s (~30.0 min) |
| Mean | 69.28 s/query |
| Median | 74.69 s/query |
| Range | 15.47–86.80 s/query |

These are end-to-end timings from a single sequential local run, including query rewriting/retrieval/reranking and external Gemini calls. Hardware details and a concurrent-user load profile were not recorded. They are not a controlled latency benchmark or an SLA. The long median response time is a clear performance limitation for interactive use.

### Existing automated tests and synthetic benchmarks

The backend's recorded local regression run completed **35 unittest tests successfully**. The test suite covers chunk/page behavior, retrieval fusion and metadata filters, Sanskrit rewrite/input handling, citation allow-listing, Gemini retry behavior, ingestion, index updates/recovery, and API request validation. Python emitted a Windows temporary SQLite-file cleanup warning at interpreter shutdown after the tests had passed; it did not change the test result.

The backend README records these **synthetic microbenchmarks** (not end-to-end user performance):

- For 3,000 chunks, SQLite batch insert/flush median: **0.086 s**, versus per-row refresh: **0.548 s** (about **6.4× faster** for that database operation).
- BM25 tokenization plus construction for 3,000 records: **0.0069 s**.
- FAISS add and persistence for 3,000 random 768-D vectors: **0.0024 s** and **0.0027 s**.
- Embedding 64 generated passages: median **1.638 s** (batch 16), **1.407 s** (batch 32), **1.426 s** (batch 64); the default batch size remains 32.

These figures show that selected local data/index operations are fast on synthetic inputs. They do not offset or explain away the much slower live API query latency, which includes model/API calls.

## 7. Recommended defensible evaluation protocol

For a faculty claim about answer accuracy, create and freeze a **human-annotated gold evaluation set** before tuning against it. Keep a separate development set for retrieval/prompt changes and a holdout test set for the final reported scores.

For every test query, annotate:

- source work and language of the question/expected answer;
- one or more gold relevant chunk IDs (or document/line locators);
- required factual points and acceptable paraphrases;
- whether the source corpus can answer it (answerable/unanswerable);
- expected source/citation targets.

Use two reviewers for factual and citation judgments where possible, then resolve disagreements. Report the set size, language/source distribution, annotation rules, disagreements, model name/date, code revision, and test date so the result can be reproduced.

Recommended metrics:

| Metric | What it evaluates |
|---|---|
| Hit@5 | Fraction of answerable queries with at least one gold passage in the final five contexts |
| Recall@25 | Fraction of all gold relevant passages recovered in the fused top 25 |
| MRR@25 / nDCG@5 | Rank quality of relevant evidence |
| Answer factuality | Human-scored required facts correct, partial, unsupported, or incorrect |
| Citation precision | Supported claim-citation links / all claim-citation links |
| Citation recall | Evidence-requiring claims with a correct citation / all evidence-requiring claims |
| Abstention precision/recall | Correct abstentions on unanswerable questions and ability to answer answerable ones |
| Language fidelity | Human check that answer follows requested English/Hindi/Marathi/Hinglish/Sanskrit setting |
| Latency/error rate | P50/P95 end-to-end time, timeout/HTTP error rate, and throughput under stated concurrency |

Do not combine these into one “accuracy” score without explicitly defining the weighting. Report retrieval and generation separately: a wrong answer caused by a missed passage differs from a correct passage that the generator misread.

## 8. Current limitations and next technical priorities

1. **Improve evidence recall/source scoping.** The live run has many citation-free answers. Add query-to-document/source diagnostics and compare dense, BM25, fused, and reranked candidates with gold chunks to locate the stage losing evidence. Add named-source filters for collections beyond the currently handled Mahabharata/Gita/Ramayana cases where the question identifies a work.
2. **Enforce and evaluate citation grounding.** Validate cited IDs and require citations for evidence-supported factual responses; add claim-to-excerpt review or a second verifier. Keep abstentions citation-free only when the gold set says the source cannot answer.
3. **Reduce latency.** Measure each stage separately; profile CPU/GPU device selection, repeated embedding/reranking, two Gemini calls (rewrite + answer), and external API time. Consider query-rewrite caching, a single-call/fallback strategy, async request handling, and a load test before claiming production readiness.
4. **Complete and audit data ingestion.** Resolve the one failed document and decide whether to resume the incomplete poetry folder. Record source provenance, document quality/encoding checks, and ingestion/index counts for each collection.
5. **Improve location granularity.** For HTML corpora, preserve section/verse IDs as explicit locators so citations identify more than the synthetic page 1 where source structure permits.
6. **Make environments reproducible.** Pin exact backend dependencies (for example with a tested lock/constraints file), record hardware and model revision/cache, and keep the API key in ignored environment configuration only.

## 9. Reproduction commands

From PowerShell, start the backend in one terminal:

```powershell
cd "D:\study\vit sem 3\EDI\edi_project_sem3\backend"
\.\venv\Scripts\Activate.ps1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Check `http://127.0.0.1:8000/health` and use `http://127.0.0.1:8000/docs` for the interactive API documentation. Ensure `backend/.env` has a valid `GEMINI_API_KEY` before starting the backend; restart the process after changing `.env` so the process loads the new setting.

In a second terminal, from `backend/`:

```powershell
\.\venv\Scripts\python.exe scripts\run_query_suite.py
```

The runner saves results after every query to `query_test_suite.json`. To run selected cases only:

```powershell
\.\venv\Scripts\python.exe scripts\run_query_suite.py --ids gita-2-47-en ramayana-ayodhya-sa
```

Run local unit tests from `backend/`:

```powershell
\.\venv\Scripts\python.exe -m unittest discover -s tests -v
```

The frontend can be started separately from `frontend/` with `npm run dev`; its API base defaults to `http://localhost:8000` and can be overridden by `NEXT_PUBLIC_ITIHASA_API_URL`.

## 10. Short answer for the faculty

> “We validate at two levels. First, retrieval diagnostics show the dense, BM25, fused and reranked passages, and every returned citation is restricted to a chunk actually given to the answer model. Second, we maintain a multilingual, source-stratified query suite and check whether citations point to expected source works. In our latest 26-query run, all requests completed, 12 matched the expected source, 13 returned no citations and one cited an unexpected Ramayana source. This is a useful integration and source-retrieval check, but it is not yet a human-verified factual-accuracy score. We are building a gold set with annotated passages and claim-level review so we can report retrieval recall, answer factuality, citation precision/recall, abstention quality, and latency separately.”

**Overall assessment:** the project has a working ingestion/indexing/RAG pipeline, persistent local indexes, multilingual retrieval components, citation metadata, and diagnostic output. The current completed API test demonstrates availability and exposes retrieval gaps, but measured factual accuracy remains unestablished until a gold-labeled human evaluation is completed.

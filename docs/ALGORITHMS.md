# Algorithms and Computational Methodologies

This document details every algorithm, mathematical formulation, heuristic, and data structure implemented in **Itihasa AI**, verified directly against the source code.

---

## Summary Index

| # | Algorithm / Methodology | Category | Primary Implementation |
|---|---|---|---|
| 1 | Streaming SHA-256 Content Deduplication | Hashing / Storage | `backend/app/routers/documents.py` (`_save_upload`, `_find_duplicate`) |
| 2 | Hybrid PDF Text-Layer & Otsu-Binarized OCR Extraction | Document Processing / CV | `backend/app/services/extraction.py` (`extract_document`, `_preprocess_for_ocr`) |
| 3 | Page-Local Structural Token Chunking & Metadata Extraction | NLP / Text Segmentation | `backend/app/services/chunking.py` (`chunk_pages`), `metadata.py` |
| 4 | Multilingual E5 Dense Passage & Query Embedding | Deep Learning / Representation | `backend/app/services/embeddings.py` (`embed_passages`, `embed_queries`) |
| 5 | Exact Inner-Product Dense Vector Search (`IndexFlatIP`) | Vector Retrieval / Search | `backend/app/services/indexes.py` (`search_dense_many`) |
| 6 | Devanagari-to-IAST Rule-Based Transliteration | Linguistics / String Transduction | `backend/app/services/indexes.py` (`devanagari_to_iast`) |
| 7 | Sanskrit-Aware Unicode Tokenization, Diacritic Folding & Suffix Stemming | NLP / Lexical Indexing | `backend/app/services/indexes.py` (`_tokens`) |
| 8 | Filtered BM25Okapi Scoring with Partial Quickselect Top-k | Lexical Retrieval / Selection | `backend/app/services/indexes.py` (`search_sparse`) |
| 9 | Reciprocal Rank Fusion (RRF) | Rank Aggregation / IR | `backend/app/services/indexes.py` (`reciprocal_rank_fusion`) |
| 10 | Cross-Encoder Pairwise Reranking | Neural Reranking / Deep Learning | `backend/app/services/reranking.py` (`rerank`) |
| 11 | Hybrid Query Language Detection | NLP Classification | `backend/app/services/retrieval.py` (`_detect_language`) |
| 12 | Follow-Up Detection, Source Scoping & Speaker-Marker Lookup | Heuristic Retrieval Routing | `backend/app/services/retrieval.py` (`_source_scope_document_ids`, `_gita_narrator_evidence`) |
| 13 | Conditional Cross-Lingual Sanskrit Query Rewriting & LLM Fallback | LLM Orchestration / Verification | `backend/app/services/retrieval.py`, `backend/app/services/llm.py` |
| 14 | Coalescing Bounded Batch Indexing & Vector Compaction | Concurrency / Index Maintenance | `backend/app/services/indexing.py`, `backend/app/services/indexes.py` (`add_document_batch`) |
| 15 | Retrieval Evaluation Metrics (Recall@k, Precision@k, MRR@k, nDCG@k) | Information Retrieval Evaluation | `backend/scripts/run_eval_v2.py` (`_metrics`) |

---

## 1. Streaming SHA-256 Content Deduplication

- **Category:** Cryptographic Hashing / Storage Optimization
- **Problem Solved:** Prevents duplicate ingestion, redundant embedding computation, and index bloat when identical historical files are uploaded multiple times (including across different filenames or folder trees).
- **Implementation:** `backend/app/routers/documents.py` — `_save_upload()`, `_hash_file()`, `_find_duplicate()`, `upload_document()`.
- **Step-by-Step Mechanism:**
  1. `upload_document()` streams incoming `UploadFile` chunks in `1 MiB` (`1024 * 1024` bytes) blocks to a staging path (`raw/<doc_id>/.<filename>.uploading`) while incrementally updating `hashlib.sha256()`.
  2. `_find_duplicate()` queries SQLite for `Document.content_sha256 == content_sha256`.
  3. If no match is found and legacy rows exist with `content_sha256 IS NULL`, it lazily hashes their stored raw files on disk, backfills `content_sha256`, and checks for a match.
  4. A partial unique index (`uq_document_content_sha256` on `content_sha256 WHERE content_sha256 IS NOT NULL`) guards against concurrent identical uploads; if `session.commit()` raises `IntegrityError`, the handler rolls back, deletes the staging record/directory, and returns the winning existing `Document`.
- **Complexity:** Time $O(B)$ in file size $B$; Space $O(1)$ streaming buffer ($1\text{ MiB}$).
- **Why Selected & Trade-offs:** Byte-exact SHA-256 avoids expensive fuzzy near-duplicate hashing and guarantees zero false positives. Limitation: semantically identical files with minor formatting/byte differences (e.g., re-saved PDF metadata) receive different digests.

---

## 2. Hybrid PDF Text-Layer & Otsu-Binarized OCR Extraction

- **Category:** Document Processing & Computer Vision Preprocessing
- **Problem Solved:** Extracts clean, page-aligned text from heterogeneous digital and scanned Indian historical documents (PDFs with mixed native/scanned pages, images, HTML, DOCX, EPUB, TXT/MD).
- **Mathematical Foundation (Otsu's Method):**
  Given a grayscale intensity histogram with normalized probabilities $p_i$ for $i \in \{0,\dots,255\}$, Otsu's thresholding selects the threshold $t^*$ that maximizes inter-class variance $\sigma_B^2(t)$ between background ($C_0 = [0, t]$) and foreground ($C_1 = [t+1, 255]$):
  $$t^* = \arg\max_{t} \; \omega_0(t)\,\omega_1(t)\,\bigl(\mu_0(t) - \mu_1(t)\bigr)^2$$
  where $\omega_0(t) = \sum_{i=0}^{t} p_i$, $\omega_1(t) = 1 - \omega_0(t)$, and $\mu_0(t), \mu_1(t)$ are the class means.
- **Implementation:** `backend/app/services/extraction.py` — `extract_document()`, `_preprocess_for_ocr()`, `_ocr()`, `_ocr_pdf_page()`, `_TextExtractor`.
- **Step-by-Step Mechanism:**
  1. **PDF (`.pdf`):** Opens via PyMuPDF (`fitz.open`). Iterates pages; calls `page.get_text("text").strip()`. If `len(text) >= 50`, uses the native text layer directly. Pages with `< 50` characters are queued for OCR.
  2. **Parallel OCR Execution:** If multiple pages require OCR, `_ocr_pdf_page()` tasks run via a bounded `ThreadPoolExecutor` (`ITIHASA_OCR_WORKERS`, default `2`), rendering each page at `OCR_DPI = 300` in RGB (`fitz.csRGB`, `alpha=False`). Page order is restored by indexing results back into `pages[page_index]`.
  3. **Image Preprocessing (`_preprocess_for_ocr`):** Converts image to RGB NumPy array → grayscale (`cv2.cvtColor(..., cv2.COLOR_RGB2GRAY)`) → global Otsu binarization (`cv2.threshold(..., 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)`).
  4. **OCR Recognition (`_ocr`):** Passes binarized image to `pytesseract.image_to_string(..., lang=config.OCR_LANGS)` (default `eng+hin+mar`).
  5. **HTML/HTM & EPUB:** `_TextExtractor(HTMLParser)` tracks tag depth to skip `<script>`, `<style>`, and `<noscript>` subtrees and joins visible text nodes with `\n`. EPUB maps each `ITEM_DOCUMENT` spine section to an incremental `page` number; HTML/TXT/MD/DOCX emit a single logical page (`page=1`).
- **Complexity:** Native PDF extraction is linear in character count; OCR cost is $O(P_{\text{ocr}} \cdot W \cdot H)$ where $W, H \propto \text{DPI}$ (`300`).
- **Advantages & Limitations:** Avoids slow OCR on digital PDFs while handling scanned pages cleanly. Limitation: global Otsu thresholding assumes roughly bimodal illumination and can degrade on unevenly lit palm-leaf/manuscript scans (where adaptive thresholding or Sauvola binarization could improve results); `.html`/`.txt` files yield `page=1` for the entire document.

---

## 3. Page-Local Structural Token Chunking & Metadata Extraction

- **Category:** NLP / Structural Text Segmentation
- **Problem Solved:** Splits extracted pages into LLM- and embedding-friendly chunks without breaking page provenance, section headings, or structured Sanskrit verse identifiers (e.g., Critical Edition 9-character IDs like `01001065a`).
- **Implementation:** `backend/app/services/chunking.py` (`chunk_pages`, `_split_page`, `_section_blocks`, `_record_blocks`, `_splitter`, `_token_length`, `TextChunk`) and `backend/app/services/metadata.py` (`extract_chunk_metadata`, `section_header_for_line`, `build_embedding_text`).
- **Step-by-Step Mechanism:**
  1. **Page Boundary Enforcement:** `chunk_pages()` processes each `PageText` independently (`page_start == page_end == page.page`), guaranteeing no chunk ever spans two pages.
  2. **Section Block Segmentation (`_section_blocks`):** Scans lines for Markdown headers (`^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$`) or tilde headers (`^\s*~{1,}\s*(.+?)\s*~*\s*$`), attaching `active_header` (`section_header`) to subsequent text blocks until the next heading.
  3. **Record Block Segmentation (`_record_blocks`):** Uses `LINE_ID_START_PATTERN` (`(?m)^[ \t]*(?=[0-9]{8}[A-Za-z](?![A-Za-z0-9]))`) to split each section at the start of 9-character line identifiers (e.g., `06024047a`).
  4. **Hierarchical Recursive Splitting (`_splitter`):** Applies LangChain `RecursiveCharacterTextSplitter` with `is_separator_regex=True`, `keep_separator="start"`, `chunk_size=512` (`ITIHASA_CHUNK_SIZE`), `chunk_overlap=90` (`ITIHASA_CHUNK_OVERLAP`), token length measured by `tiktoken` (`cl100k_base`), and separators:
     1. `"\n\n------------------------------------------------------------------------\n\n"`
     2. `"\n\n"`
     3. `r"\n(?=[0-9]{8}[a-zA-Z ])"`
     4. `" "`
     5. `""` (character/token fallback)
  5. **Metadata Propagation & Contextual Embedding Prefix (`build_embedding_text`):**
     For each chunk, `extract_chunk_metadata()` extracts all `LINE_ID_PATTERN` matches (`line_ids`), sets `line_id = line_ids[0]`, `book_number = line_id[:2]`, and `parvan = int(book_number)`. When generating embeddings and BM25 tokens, `TextChunk.embedding_text` prepends `[section_header=... | book_number=... | parvan=... | line_id=... | line_ids=...]\n` to the chunk text, while SQLite `Chunk.text` and API citations preserve the clean original text.
- **Complexity:** For a page of length $N$ characters, regex scans run in $O(N)$; `tiktoken` length evaluation inside recursive splitting runs in $O(N \cdot d)$ where $d \le 5$ is separator recursion depth.

---

## 4. Multilingual E5 Dense Passage & Query Embedding

- **Category:** Deep Learning / Cross-Lingual Semantic Representation
- **Problem Solved:** Maps multilingual text (English, Hindi, Marathi, Sanskrit in Devanagari and IAST) into a shared 768-dimensional semantic vector space.
- **Mathematical Foundation:**
  Uses the `intfloat/multilingual-e5-base` Transformer bi-encoder (XLM-RoBERTa base architecture, $d = 768$). Inputs are formatted with asymmetric task prefixes (`"passage: "` for documents, `"query: "` for queries) and L2-normalized onto the unit hypersphere:
  $$\hat{\mathbf{v}} = \frac{\mathbf{v}}{\|\mathbf{v}\|_2} \in \mathbb{R}^{768}, \quad \|\hat{\mathbf{v}}\|_2 = 1$$
- **Implementation:** `backend/app/services/embeddings.py` — `_get_model()`, `embed_passages()`, `embed_queries()`, `embed_query()`.
- **Step-by-Step Mechanism:**
  1. Lazy-loads `SentenceTransformer` under `_model_lock`, resolving accelerator via `device.resolve_device()` (`cuda` → `xpu` → `mps` → `cpu`).
  2. `embed_passages()` slices passages into batches of `EMBEDDING_BATCH_SIZE = 32`, prepends `"passage: "`, encodes with `normalize_embeddings=True`, casts to `np.float32`, invokes progress callbacks, and concatenates batch arrays.
  3. `embed_queries()` prepends `"query: "` to all retrieval query variants and encodes them in a single batched `model.encode()` call.
- **Complexity:** Forward pass time $O(B \cdot L^2)$ per transformer attention layer for batch size $B$ and sequence length $L$ (capped at model max sequence length); Space $O(N \cdot 768 \cdot 4\text{ bytes}) \approx 3\text{ KB/chunk}$.

---

## 5. Exact Inner-Product Dense Vector Search (`IndexFlatIP`)

- **Category:** Vector Similarity Search
- **Problem Solved:** Performs exact nearest-neighbor retrieval over all indexed chunk embeddings (and supports exact metadata pre-filtering).
- **Mathematical Foundation:**
  Because passage vectors $\hat{\mathbf{p}}$ and query vectors $\hat{\mathbf{q}}$ are L2-normalized, inner product equals cosine similarity:
  $$\text{sim}(\hat{\mathbf{q}}, \hat{\mathbf{p}}) = \langle \hat{\mathbf{q}}, \hat{\mathbf{p}} \rangle = \frac{\mathbf{q} \cdot \mathbf{p}}{\|\mathbf{q}\|_2 \|\mathbf{p}\|_2} = \cos(\theta)$$
- **Implementation:** `backend/app/services/indexes.py` — `search_dense_many()`, `search_dense()`.
- **Step-by-Step Mechanism:**
  1. Filters out empty query strings while preserving index alignment in the returned list.
  2. Calls `embed_queries(active_queries)` once for all query variants.
  3. If `allowed_ids` is provided, maps allowed SQLite `chunk_id`s to FAISS positions via `_dense_positions_by_id` in $O(|\text{allowed\_ids}|)$ and constructs `faiss.SearchParameters` with `faiss.IDSelectorBatch(selected_positions)`.
  4. Executes `_dense_index.search(query_vectors, search_limit, params=search_params)` for `top_k = 30` (`DENSE_TOP_K`) and maps valid positions (`index >= 0` and finite score) back to SQLite `chunk_id`s.
- **Complexity:** Brute-force exact scan $O(Q \cdot N \cdot d)$ per batch of $Q$ queries over $N$ vectors (or $N_{\text{allowed}}$ when filtered) of dimension $d = 768$. Space: $N \cdot 768 \cdot 4\text{ bytes}$ (~929 MB for 316,812 vectors).
- **Why Selected & Alternatives:** Exact recall with zero approximation loss and native `IDSelectorBatch` filtering support; alternatives for larger scale ($>10^6$ vectors) include `IndexIVFFlat` or `IndexHNSWFlat`.

---

## 6. Devanagari-to-IAST Rule-Based Transliteration

- **Category:** Computational Linguistics / Deterministic String Transduction
- **Problem Solved:** Bridges script mismatch when users query in Devanagari Sanskrit (`रामः वनं गच्छति`) against corpus texts stored in Romanized IAST (`rāmaḥ vanaṃ gacchati`).
- **Implementation:** `backend/app/services/indexes.py` — `devanagari_to_iast()`.
- **Step-by-Step Mechanism:**
  Single-pass left-to-right finite-state transducer over Unicode code points:
  1. **Consonant (`_DEVANAGARI_CONSONANTS`):** Emits IAST consonant mapping; checks lookahead for Nukta (`़`, mapping `क→q`, `ख→x`, `ग→ġ`, `ज→z`, `ड→ṛ`, `ढ→ṛh`, `फ→f`).
  2. **Inherent Vowel / Virama / Matra Resolution:** If followed by Virama (`्`), consumes it without emitting a vowel; else if followed by a dependent vowel sign (`_DEVANAGARI_VOWEL_SIGNS`), emits the mapped vowel; else appends the inherent Sanskrit vowel `"a"`.
  3. **Independent Vowels (`_DEVANAGARI_VOWELS`) & Marks (`_DEVANAGARI_MARKS`):** Maps anusvāra (`ं→ṃ`), candrabindu (`ँ→m̐`), visarga (`ः→ḥ`), and avagraha (`ऽ→'`).
  4. Non-Devanagari characters pass through unchanged.
- **Complexity:** Time $O(L)$, Space $O(L)$ for query string length $L$.

---

## 7. Sanskrit-Aware Unicode Tokenization, Diacritic Folding & Suffix Stemming

- **Category:** NLP / Lexical Normalization
- **Problem Solved:** Ensures BM25 sparse search matches exact line IDs (`01001065a`), Devanagari tokens with matras, IAST words with diacritics (`rāma`), plain ASCII transliterations (`rama`), and inflected Sanskrit case endings (`rāmasya` → `rāma` / `ram`).
- **Implementation:** `backend/app/services/indexes.py` — `_tokens()`.
- **Step-by-Step Mechanism:**
  1. Applies Unicode `NFC` normalization and `casefold()`.
  2. Scans characters; accumulates contiguous sequences where `char.isalnum()`, `char == "_"`, or `unicodedata.category(char).startswith("M")` (preserving combining marks on Devanagari and IAST).
  3. For each token, emits the original token.
  4. If any character has `"LATIN"` in `unicodedata.name(char, "")`:
     - **Diacritic Folding:** Computes `NFKD` decomposition and strips combining marks (`category.startswith("M")`), emitting `folded` if different (e.g., `rāma` → `rama`). (Devanagari marks are intentionally NOT stripped because matras/virama carry phonemic information.)
     - **Suffix Stemming:** Strips the first matching longest-first Sanskrit Latin case suffix from `_SANSKRIT_LATIN_SUFFIXES` (`anam`, `ebhyah`, `ebhyas`, `ebhyam`, `asya`, `ena`, `esu`, `at`, `ah`, `am`, `as`, `a`, `i`) provided the remaining stem has length $\ge 3$, emitting `stemmed`.
     - **Final `-a` Stemming:** If `len(stemmed) >= 4` and `stemmed.endswith("a")`, also emits `stemmed[:-1]` (e.g., `rāma` → `ram`, while `rāmāyaṇa` → `rāmāyaṇ` / `ramayan`, avoiding false overlap with `ram`).
- **Complexity:** Time $O(L)$ per string of length $L$; Space $O(T)$ expanded tokens.

---

## 8. Filtered BM25Okapi Scoring with Partial Quickselect Top-k

- **Category:** Lexical Information Retrieval / Selection Algorithm
- **Problem Solved:** Scores exact keywords, Sanskrit compounds, and verse IDs across 316,812+ chunks efficiently, avoiding full $O(N \log N)$ sorts and avoiding scoring out-of-scope chunks when filters are active.
- **Mathematical Foundation (BM25Okapi):**
  For query $Q = \{q_1, \dots, q_m\}$ and document $D$, `rank_bm25.BM25Okapi` scores:
  $$\text{BM25}(D, Q) = \sum_{i=1}^{m} \text{IDF}(q_i) \cdot \frac{f(q_i, D) \cdot (k_1 + 1)}{f(q_i, D) + k_1 \cdot \left(1 - b + b \cdot \frac{|D|}{\text{avgdl}}\right)}$$
  where $\text{IDF}(q_i) = \ln\left(\frac{N - n(q_i) + 0.5}{n(q_i) + 0.5} + 1\right)$ (library default $k_1 = 1.5, b = 0.75$).
- **Implementation:** `backend/app/services/indexes.py` — `search_sparse()`.
- **Step-by-Step Mechanism:**
  1. If `allowed_ids` is `None`, calls `_bm25.get_scores(_tokens(query))` over all $N$ documents; if `allowed_ids` is set, maps to `eligible_indexes` and calls `_bm25.get_batch_scores(_tokens(query), eligible_indexes.tolist())` so only eligible chunks are scored.
  2. Filters to `positive_positions = np.flatnonzero(scores > 0)`.
  3. **Partial Selection (`np.partition`):** If `positive_positions.size > top_k` (`top_k = 30`), uses `np.partition(positive_scores, -top_k)[-top_k]` (Introselect, expected $O(M)$) to find the top-$k$ cutoff without sorting all $M$ positive hits. Handles ties deterministically by taking all elements $> \text{cutoff}$ plus the needed prefix of elements $== \text{cutoff}$.
  4. Sorts only the $\le k$ selected positions by `(-scores[position], eligible_indexes[position])` and maps back to `_sparse_chunk_ids`.
- **Complexity:** Scoring $O(M_{\text{eligible}} \cdot |Q|)$; Top-$k$ selection $O(M_{\text{pos}} + k \log k)$ instead of $O(M_{\text{pos}} \log M_{\text{pos}})$.

---

## 9. Reciprocal Rank Fusion (RRF)

- **Category:** Rank Aggregation / Hybrid Retrieval
- **Problem Solved:** Combines heterogeneous, uncalibrated ranked lists from dense cosine search, sparse BM25 search, and optional multi-query variants without requiring score normalization.
- **Mathematical Foundation:**
  For a candidate chunk $d$ appearing across ranked lists $R_1, \dots, R_m$ with 1-based rank $r_j(d)$ in list $R_j$:
  $$\text{RRF}(d) = \sum_{j:\, d \in R_j} \frac{1}{k + r_j(d)}, \quad k = 60 \text{ (configured via } \texttt{RRF\_K}\text{)}$$
- **Implementation:** `backend/app/services/indexes.py` — `reciprocal_rank_fusion()` and `backend/app/services/retrieval.py` (`answer_query()`).
- **Step-by-Step Mechanism:**
  1. Collects all `dense_lists` (top 30 each) and `sparse_lists` (top 30 each) across all query variants.
  2. Accumulates $1 / (60 + \text{rank})$ per `chunk_id` in a dictionary.
  3. Sorts descending by fused score with deterministic tie-breaking by ascending `chunk_id` (`key=lambda item: (-item[1], item[0])`), keeping `FUSED_TOP_K = 10` candidates for reranking.
- **Complexity:** Time $O(L + U \log U)$ where $L$ is total hits across ranked lists and $U$ is unique candidate chunks; Space $O(U)$.

---

## 10. Cross-Encoder Pairwise Reranking

- **Category:** Neural Information Retrieval / Deep Learning Reranking
- **Problem Solved:** Refines the top `10` RRF candidates down to the top `5` passages (`RERANKED_TOP_K = 5`) using full cross-attention between the query and each passage text.
- **Mathematical Foundation:**
  Unlike bi-encoders that encode query and passage separately, `BAAI/bge-reranker-v2-m3` (XLM-RoBERTa-large based multilingual cross-encoder) concatenates `[CLS] query [SEP] passage [SEP]` up to `RERANKER_MAX_LENGTH = 512` tokens and outputs a scalar relevance logit $s(q, p) \in \mathbb{R}$.
- **Implementation:** `backend/app/services/reranking.py` — `rerank()`, `_get_model()`.
- **Step-by-Step Mechanism:**
  1. Forms `pairs = [(rerank_query, chunk.text) for chunk in fused_chunks]`, where `rerank_query = "\n".join(retrieval_queries)`.
  2. Acquires `_prediction_lock` (serializing concurrent model inference) and runs `_get_model().predict(pairs, batch_size=8, show_progress_bar=False)`.
  3. Validates finite scores (`np.isfinite(scores).all()`) and sorts descending by `(-score, original_position)`, returning the top `5` `(chunk_id, score)` pairs.
- **Complexity:** Time $O(C \cdot L_{\text{pair}}^2)$ for $C \le 10$ candidates and $L_{\text{pair}} \le 512$ tokens. Measured CPU latency on `eval_results_identifier_pilot.json` was ~33.8 s median (`p50`) for 10–25 candidates, making reranking the dominant CPU bottleneck.

---

## 11. Hybrid Query Language Detection

- **Category:** NLP / Language Identification
- **Problem Solved:** Distinguishes Sanskrit (often misclassified as Hindi/Nepali/English by statistical n-gram detectors) from English, Hindi, and Marathi to route transliteration, query rewriting, and answer language selection.
- **Implementation:** `backend/app/services/retrieval.py` — `_detect_language()`.
- **Step-by-Step Mechanism:**
  1. **IAST Check:** Returns `"sa"` if any character is in `_SANSKRIT_IAST_MARKERS` (`āīūṛṝḷṃḥṅñṭḍṇśṣ`).
  2. **Devanagari Sanskrit Marker Check:** Returns `"sa"` if any substring in `_SANSKRIT_DEVANAGARI_MARKERS` (e.g., `किमर्थं`, `कथम्`, `भवति`, `गच्छति`, `धर्मः`) appears.
  3. **ASCII Sanskrit Marker Check:** Returns `"sa"` if $\ge 2$ tokens from `_tokens(question)` intersect `_SANSKRIT_ASCII_MARKERS` (e.g., `kimartham`, `katham`, `bhavati`, `gacchati`).
  4. **Statistical Fallback:** Calls `langdetect.detect(question)` (seeded with `DetectorFactory.seed = 0` for determinism). If result is in `{"en", "hi", "mr"}`, returns it; otherwise defaults to `"en"`.
- **Complexity:** Time $O(L)$ in query length $L$.

---

## 12. Follow-Up Detection, Source Scoping & Speaker-Marker Lookup

- **Category:** Heuristic Query Routing & Domain-Specific Retrieval
- **Problem Solved:** Resolves anaphoric follow-up queries, restricts search noise when a specific Indian epic is named, and guarantees accurate speaker attribution for Bhagavad Gita narrator questions.
- **Implementation:** `backend/app/services/retrieval.py` — `_is_follow_up_question()`, `_contextual_retrieval_query()`, `_source_scope_document_ids()`, `_asks_about_dhritarashtra_narrator()`, `_gita_narrator_evidence()`.
- **Mechanisms:**
  1. **Follow-Up Contextualization:** `_is_follow_up_question()` checks English pronouns (`he`, `his`, `they`, `former`, `latter`, etc.) and English/Hindi/Marathi follow-up phrases (`what about`, `उसका`, `त्याचा`, etc.). When true and `history` is non-empty, `_contextual_retrieval_query()` appends a reformulated query concatenating up to the last `4` turns (`history[-4:]`) alongside the original question.
  2. **Epic Source Scoping (`_source_scope_document_ids`):** Matches Multilingual/Devanagari/IAST aliases for **Bhagavad Gita** (scopes to `mbh06.txt`), **Ramayana** (scopes to `ram_*`/`ram2-*`, or `ram_02`/`ram2-3*` when Ayodhyakanda/Rama+Ayodhya is mentioned), or **Mahabharata** (scopes to `mbh*`).
  3. **Gita Speaker-Marker Fast Path (`_gita_narrator_evidence`):** When a query asks who narrates/speaks to Dhritarashtra (in English, Hindi, or Marathi), directly queries SQLite within `MBh06.txt` for the chunk containing `"संजय उवाच"` and `"किमकुर्वत संजय"`, extracts its 8-digit chapter ID, fetches the paired `"<chapter_id>  धृतराष्ट्र उवाच"` chunk, reranks those paired chunks, and sends them directly to the LLM, bypassing full-corpus dense/sparse search.

---

## 13. Conditional Cross-Lingual Sanskrit Query Rewriting & LLM Fallback

- **Category:** LLM Orchestration, Query Expansion & Output Verification
- **Problem Solved:** Minimizes latency on queries that already match well while bridging English/Hindi/Marathi queries to Sanskrit source terminology when initial retrieval diverges, and enforces citation allow-listing.
- **Implementation:** `backend/app/services/retrieval.py` (`answer_query`) and `backend/app/services/llm.py` (`rewrite_query_for_sanskrit`, `generate_answer`, `_generate_with_fallback`, `_generate_content_with_retry`).
- **Step-by-Step Mechanism:**
  1. **Eager vs. Conditional Rewriting:**
     - If `input_language == "Sanskrit"`, runs `rewrite_query_for_sanskrit()` eagerly and also adds `devanagari_to_iast(question)`.
     - If `input_language != "Sanskrit"`, runs initial dense (`top_k=30`) + sparse (`top_k=30`) search first. Only if `len(set(dense_ids) & set(sparse_ids)) < 2` **and** `_has_structured_sanskrit_source()` is true (checks up to 32 `Chunk` rows with 9-char `line_id` + Devanagari script), it invokes `rewrite_query_for_sanskrit()` to generate up to 2 validated Sanskrit queries (verified to contain Devanagari or IAST diacritics and length $\le 500$), then runs an additional search pass.
  2. **Provider Selection & Fallback (`_generate_with_fallback`):**
     - `gemini`: Calls `google-genai` (`gemini-3.5-flash-lite`) with `response_mime_type="application/json"` and up to `3` attempts (`2**attempt` s exponential backoff on HTTP `429, 500, 502, 503, 504`).
     - `ollama`: Calls local `OLLAMA_BASE_URL/api/chat` (`format="json"`, `temperature=0`, `num_predict=160`, `num_thread=8`, `keep_alive="15m"`).
     - `ollama_fallback` (default): Tries Ollama first; automatically falls back to Gemini if Ollama errors, returns invalid JSON, omits all context `chunk_db_id`s, or opens its first sentence with an abstention phrase (`"cannot verify"`, `"insufficient evidence"`, Hindi/Marathi equivalents) despite non-empty context.
  3. **Server-Side Citation Allow-Listing:** `retrieval.py` intersects `generated.cited_chunk_ids` with `set(context_ids)` (preserving order via `dict.fromkeys`), silently discarding any hallucinated or out-of-context chunk IDs before building `Citation` objects.

---

## 14. Coalescing Bounded Batch Indexing & Vector Compaction

- **Category:** Concurrent Queueing & Index Maintenance
- **Problem Solved:** Eliminates per-document BM25 full-corpus rebuild overhead during bulk uploads and removes stale vectors cleanly on re-ingestion without leaving gaps in FAISS ID mappings.
- **Implementation:** `backend/app/services/indexing.py` (`_run_worker`, `queue_index_update`) and `backend/app/services/indexes.py` (`add_document_batch`).
- **Step-by-Step Mechanism:**
  1. `indexing.py` runs a single non-daemon worker thread reading from a bounded queue (`INDEX_QUEUE_MAX_DOCUMENTS = 32`).
  2. Upon dequeuing one request, it waits up to `INDEX_BATCH_WINDOW_SECONDS = 0.25` s to coalesce up to `INDEX_BATCH_MAX_DOCUMENTS = 16` pending documents into one batch.
  3. Inside `add_document_batch()` (protected by `_lock = RLock()`):
     - Verifies document existence in SQLite and concatenates all `(N_i, d)` embedding arrays.
     - **Stale Vector Compaction:** Checks `_dense_chunk_ids` against `active_chunk_ids` in SQLite and `replacement_chunk_ids`. If any vector is deleted/replaced, reconstructs retained vectors via `_dense_index.reconstruct(position)` into a fresh `faiss.IndexFlatIP`.
     - Appends the new batch via `_dense_index.add(combined_vectors)` and persists atomically (`faiss.write_index` to `.tmp` + `replace`).
     - Rebuilds `BM25Okapi` once for the entire batch via `rebuild_sparse(session)` and pickles `{chunk_ids, tokenized_corpus, bm25, tokenizer_version: 3}` atomically.
- **Why Selected:** `rank_bm25` lacks an incremental `add()` API, so batching up to 16 documents amortizes $O(N_{\text{corpus}})$ BM25 rebuilds by up to $16\times$.

---

## 15. Retrieval Evaluation Metrics (`run_eval_v2.py`)

- **Category:** Offline Information Retrieval Evaluation
- **Implementation:** `backend/scripts/run_eval_v2.py` (`_metrics`), `backend/scripts/build_eval_dataset.py`, `backend/scripts/verify_eval_dataset.py`.
- **Mathematical Formulations ($k = 5$):**
  Given ranked retrieved list $R = [c_1, c_2, \dots]$ and ground-truth relevant set $G$:
  - **Recall@5:** $\frac{|R_{1..5} \cap G|}{|G|}$
  - **Precision@5:** $\frac{|R_{1..5} \cap G|}{5}$
  - **Hit@5:** $\mathbb{I}(|R_{1..5} \cap G| > 0)$
  - **MRR@k ($k \in \{5, 30\}$):** $\frac{1}{\min\{r \le k : c_r \in G\}}$ (or $0$ if none in top $k$)
  - **nDCG@5 (binary relevance):**
    $$\text{DCG}@5 = \sum_{r=1}^{\min(5, |R|)} \frac{\mathbb{I}(c_r \in G)}{\log_2(r + 1)}, \quad \text{IDCG}@5 = \sum_{r=1}^{\min(5, |G|)} \frac{1}{\log_2(r + 1)}, \quad \text{nDCG}@5 = \frac{\text{DCG}@5}{\text{IDCG}@5}$$
- **Verified Recorded Benchmark Results (`backend/dataset/evaluation/eval_results_identifier_en.json`):**
  On 45 deterministic English exact-line-identifier queries sampled across 18 Mahabharata documents (`eval_dataset_identifier_en.json`, `reranking_included=False`):
  - **Dense only:** Recall@5 = `0.378`, MRR@5 = `0.235`, nDCG@5 = `0.270`, mean latency = `266.0 ms` (`p50 = 88.9 ms`)
  - **Sparse (BM25) only:** Recall@5 = `0.467`, MRR@5 = `0.467`, nDCG@5 = `0.467`, mean latency = `690.0 ms` (`p50 = 694.9 ms`)
  - **RRF Fused:** Recall@5 = `0.622`, MRR@5 = `0.541`, nDCG@5 = `0.562`, mean fusion latency = `6.8 ms` (`p50 = 6.0 ms`)

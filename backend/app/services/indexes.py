import logging
import pickle
import unicodedata
from pathlib import Path
from threading import RLock
from time import perf_counter
from typing import Sequence

import faiss
import numpy as np
from rank_bm25 import BM25Okapi
from sqlmodel import Session, select

from app import config
from app.models import Chunk, Document
from app.services.embeddings import embed_passages, embed_queries
from app.services.metadata import build_embedding_text

_lock = RLock()
_dense_index: faiss.Index | None = None
_dense_chunk_ids: list[int] = []
_dense_positions_by_id: dict[int, int] = {}
_bm25: BM25Okapi | None = None
_sparse_chunk_ids: list[int] = []
_sparse_corpus: list[list[str]] = []
logger = logging.getLogger(__name__)

_LEGACY_EMBEDDING_MODEL = "intfloat/multilingual-e5-base"
_DEVANAGARI_VOWELS = {
    "अ": "a", "आ": "ā", "इ": "i", "ई": "ī", "उ": "u", "ऊ": "ū",
    "ऋ": "ṛ", "ॠ": "ṝ", "ऌ": "ḷ", "ॡ": "ḹ", "ए": "e", "ऐ": "ai",
    "ओ": "o", "औ": "au",
}
_DEVANAGARI_VOWEL_SIGNS = {
    "ा": "ā", "ि": "i", "ी": "ī", "ु": "u", "ू": "ū", "ृ": "ṛ",
    "ॄ": "ṝ", "ॢ": "ḷ", "ॣ": "ḹ", "े": "e", "ै": "ai", "ो": "o",
    "ौ": "au",
}
_DEVANAGARI_CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "ṅ",
    "च": "c", "छ": "ch", "ज": "j", "झ": "jh", "ञ": "ñ",
    "ट": "ṭ", "ठ": "ṭh", "ड": "ḍ", "ढ": "ḍh", "ण": "ṇ",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "व": "v", "श": "ś",
    "ष": "ṣ", "स": "s", "ह": "h", "ळ": "ḷ",
}
_DEVANAGARI_MARKS = {"ं": "ṃ", "ँ": "m̐", "ः": "ḥ", "ऽ": "'"}
_SANSKRIT_LATIN_SUFFIXES = tuple(
    "".join(
        char
        for char in unicodedata.normalize("NFKD", suffix.casefold())
        if not unicodedata.category(char).startswith("M")
    )
    for suffix in (
        "ānām", "ebhyaḥ", "ebhyas", "ebhyām", "asya", "ena",
        "eṣu", "esu", "āt", "āḥ", "ah", "aḥ", "am", "as", "ā", "ī",
    )
)


def devanagari_to_iast(text: str) -> str:
    """Transliterate Devanagari Sanskrit query text to searchable IAST."""
    output: list[str] = []
    index = 0
    while index < len(text):
        character = text[index]
        if character in _DEVANAGARI_CONSONANTS:
            output.append(_DEVANAGARI_CONSONANTS[character])
            index += 1
            if index < len(text) and text[index] == "़":
                nukta_forms = {"क": "q", "ख": "x", "ग": "ġ", "ज": "z", "ड": "ṛ", "ढ": "ṛh", "फ": "f"}
                output[-1] = nukta_forms.get(character, output[-1])
                index += 1
            if index < len(text) and text[index] == "्":
                index += 1
            elif index < len(text) and text[index] in _DEVANAGARI_VOWEL_SIGNS:
                output.append(_DEVANAGARI_VOWEL_SIGNS[text[index]])
                index += 1
            else:
                output.append("a")
        elif character in _DEVANAGARI_VOWELS:
            output.append(_DEVANAGARI_VOWELS[character])
            index += 1
        elif character in _DEVANAGARI_MARKS:
            output.append(_DEVANAGARI_MARKS[character])
            index += 1
        else:
            output.append(character)
            index += 1
    return "".join(output)


def _tokens(text: str) -> list[str]:
    normalized_text = unicodedata.normalize("NFC", text).casefold()
    tokens: list[str] = []
    current: list[str] = []
    for character in normalized_text:
        if (
            character.isalnum()
            or character == "_"
            or unicodedata.category(character).startswith("M")
        ):
            current.append(character)
        elif current:
            tokens.append("".join(current))
            current.clear()
    if current:
        tokens.append("".join(current))

    # Sanskrit sources often mix IAST with plain ASCII transliteration. Fold
    # Latin diacritics so "rāma" and "rama" share sparse-index terms, while
    # retaining Devanagari marks (which carry vowel/consonant information).
    expanded: list[str] = []
    for token in tokens:
        is_latin = any("LATIN" in unicodedata.name(char, "") for char in token)
        expanded.append(token)
        folded = (
            "".join(
                char
                for char in unicodedata.normalize("NFKD", token)
                if not unicodedata.category(char).startswith("M")
            )
            if is_latin
            else token
        )
        if folded != token:
            expanded.append(folded)
        if is_latin:
            stemmed = folded
            for folded_suffix in _SANSKRIT_LATIN_SUFFIXES:
                if (
                    stemmed.endswith(folded_suffix)
                    and len(stemmed) - len(folded_suffix) >= 3
                ):
                    stemmed = stemmed[: -len(folded_suffix)]
                    expanded.append(stemmed)
                    break
            if len(stemmed) >= 4 and stemmed.endswith("a"):
                expanded.append(stemmed[:-1])
    return expanded


def _chunk_search_text(chunk: Chunk) -> str:
    return build_embedding_text(
        chunk.text,
        book_number=chunk.book_number,
        parvan=chunk.parvan,
        line_ids=chunk.line_ids,
        section_header=chunk.section_header,
    )


def _all_chunks(session: Session) -> list[Chunk]:
    return list(session.exec(select(Chunk).order_by(Chunk.id)).all())


def _write_pickle(path: Path, value: object) -> None:
    temporary_path = path.with_suffix(path.suffix + ".tmp")
    with temporary_path.open("wb") as file:
        pickle.dump(value, file, protocol=pickle.HIGHEST_PROTOCOL)
    temporary_path.replace(path)


def _persist_dense() -> None:
    if _dense_index is not None:
        temporary_path = config.FAISS_INDEX_PATH.with_suffix(".index.tmp")
        faiss.write_index(_dense_index, str(temporary_path))
        temporary_path.replace(config.FAISS_INDEX_PATH)
    else:
        config.FAISS_INDEX_PATH.unlink(missing_ok=True)
    _write_pickle(
        config.FAISS_META_PATH,
        {
            "chunk_ids": _dense_chunk_ids,
            "embedding_model": config.EMBEDDING_MODEL,
        },
    )


def _persist_sparse() -> None:
    _write_pickle(
        config.BM25_INDEX_PATH,
        {
            "chunk_ids": _sparse_chunk_ids,
            "tokenized_corpus": _sparse_corpus,
            "bm25": _bm25,
            "tokenizer_version": 3,
        },
    )


def _set_dense_chunk_ids(chunk_ids: Sequence[int]) -> None:
    global _dense_chunk_ids, _dense_positions_by_id
    _dense_chunk_ids = list(chunk_ids)
    _dense_positions_by_id = {
        chunk_id: position for position, chunk_id in enumerate(_dense_chunk_ids)
    }


def _append_dense_chunk_ids(chunk_ids: Sequence[int]) -> None:
    start = len(_dense_chunk_ids)
    appended_ids = list(chunk_ids)
    _dense_chunk_ids.extend(appended_ids)
    _dense_positions_by_id.update(
        (chunk_id, start + offset)
        for offset, chunk_id in enumerate(appended_ids)
    )


def rebuild_sparse(session: Session) -> None:
    global _bm25, _sparse_chunk_ids, _sparse_corpus
    with _lock:
        chunks = _all_chunks(session)
        _sparse_chunk_ids = [int(chunk.id) for chunk in chunks if chunk.id is not None]
        _sparse_corpus = [_tokens(_chunk_search_text(chunk)) for chunk in chunks]
        _bm25 = BM25Okapi(_sparse_corpus) if _sparse_corpus else None
        config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        _persist_sparse()


def _load_sparse(session: Session) -> None:
    global _bm25, _sparse_chunk_ids, _sparse_corpus
    expected_ids = [
        int(chunk.id)
        for chunk in _all_chunks(session)
        if chunk.id is not None
    ]
    try:
        with config.BM25_INDEX_PATH.open("rb") as file:
            metadata = pickle.load(file)
        chunk_ids = metadata["chunk_ids"]
        corpus = metadata["tokenized_corpus"]
        if (
            metadata.get("tokenizer_version") != 3
            or chunk_ids != expected_ids
            or len(corpus) != len(expected_ids)
        ):
            raise ValueError("Saved sparse index does not match database chunks")
        saved_bm25 = metadata.get("bm25")
        if saved_bm25 is not None and not isinstance(saved_bm25, BM25Okapi):
            raise TypeError("Saved BM25 object has an unexpected type")
        _sparse_chunk_ids = list(chunk_ids)
        _sparse_corpus = corpus
        _bm25 = saved_bm25 or (BM25Okapi(_sparse_corpus) if _sparse_corpus else None)
        if saved_bm25 is None:
            _persist_sparse()
    except (
        OSError,
        EOFError,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        pickle.UnpicklingError,
    ):
        rebuild_sparse(session)


def _rebuild_dense(chunks: Sequence[Chunk]) -> None:
    global _dense_index, _dense_chunk_ids
    if not chunks:
        _dense_index = None
        _set_dense_chunk_ids([])
        config.FAISS_INDEX_PATH.unlink(missing_ok=True)
        _write_pickle(
            config.FAISS_META_PATH,
            {"chunk_ids": [], "embedding_model": config.EMBEDDING_MODEL},
        )
        return
    vectors = embed_passages([_chunk_search_text(chunk) for chunk in chunks])
    index = faiss.IndexFlatIP(vectors.shape[1])
    index.add(vectors)
    _dense_index = index
    _set_dense_chunk_ids(
        [int(chunk.id) for chunk in chunks if chunk.id is not None]
    )
    _persist_dense()


def load_indexes(session: Session) -> None:
    global _dense_index, _dense_chunk_ids
    with _lock:
        config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        chunks = _all_chunks(session)
        chunk_ids = [int(chunk.id) for chunk in chunks if chunk.id is not None]
        try:
            with config.FAISS_META_PATH.open("rb") as file:
                metadata = pickle.load(file)
            saved_ids = metadata["chunk_ids"]
            loaded_index = (
                faiss.read_index(str(config.FAISS_INDEX_PATH))
                if config.FAISS_INDEX_PATH.exists()
                else None
            )
            if loaded_index is None and not saved_ids and not chunk_ids:
                _dense_index = None
                _set_dense_chunk_ids([])
            elif (
                (
                    metadata.get("embedding_model") == config.EMBEDDING_MODEL
                    or (
                        metadata.get("embedding_model") is None
                        and config.EMBEDDING_MODEL == _LEGACY_EMBEDDING_MODEL
                    )
                )
                and loaded_index is not None
                and loaded_index.ntotal == len(saved_ids)
                and len(set(saved_ids)) == len(saved_ids)
                and set(saved_ids).issubset(chunk_ids)
            ):
                _dense_index = loaded_index
                _set_dense_chunk_ids(saved_ids)
                saved_id_set = set(saved_ids)
                missing_chunks = [
                    chunk
                    for chunk in chunks
                    if chunk.id is not None and int(chunk.id) not in saved_id_set
                ]
                if missing_chunks:
                    logger.warning(
                        "Adding chunks missing from saved dense index "
                        "(existing_vectors=%d, missing_vectors=%d)",
                        len(saved_ids),
                        len(missing_chunks),
                    )
                    vectors = embed_passages(
                        [_chunk_search_text(chunk) for chunk in missing_chunks]
                    )
                    add_vectors(missing_chunks, vectors)
            else:
                _rebuild_dense(chunks)
        except (
            OSError,
            EOFError,
            KeyError,
            ValueError,
            TypeError,
            AttributeError,
            RuntimeError,
            pickle.UnpicklingError,
        ):
            _rebuild_dense(chunks)
        _load_sparse(session)


def add_vectors(chunks: Sequence[Chunk], vectors: np.ndarray) -> None:
    global _dense_index, _dense_chunk_ids
    if not chunks:
        return
    with _lock:
        if _dense_index is None:
            _dense_index = faiss.IndexFlatIP(vectors.shape[1])
        elif _dense_index.d != vectors.shape[1]:
            raise ValueError("Embedding dimensions do not match the saved FAISS index")
        _dense_index.add(vectors)
        _append_dense_chunk_ids(
            [int(chunk.id) for chunk in chunks if chunk.id is not None]
        )
        config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        _persist_dense()


def add_document_vectors(
    session: Session,
    document_id: str,
    chunks: Sequence[Chunk],
    vectors: np.ndarray,
) -> bool:
    with _lock:
        if session.get(Document, document_id) is None:
            return False
        add_vectors(chunks, vectors)
        return True


def add_document_batch(
    session: Session,
    updates: Sequence[tuple[str, Sequence[Chunk], np.ndarray]],
) -> set[str]:
    global _dense_index, _dense_chunk_ids
    with _lock:
        requested_ids = {document_id for document_id, _, _ in updates}
        existing_ids = (
            set(
                session.exec(
                    select(Document.id).where(Document.id.in_(requested_ids))
                ).all()
            )
            if requested_ids
            else set()
        )
        valid_updates = [
            (document_id, chunks, vectors)
            for document_id, chunks, vectors in updates
            if document_id in existing_ids
        ]
        if not valid_updates:
            return set()

        vector_updates = [
            (document_id, chunks, vectors)
            for document_id, chunks, vectors in valid_updates
            if chunks
        ]
        chunk_ids: list[int] = []
        vector_batches: list[np.ndarray] = []
        for _, chunks, vectors in vector_updates:
            if vectors.ndim != 2 or vectors.shape[0] != len(chunks):
                raise ValueError("Each chunk must have exactly one embedding vector")
            if any(chunk.id is None for chunk in chunks):
                raise ValueError("All chunks must be persisted before indexing")
            chunk_ids.extend(int(chunk.id) for chunk in chunks if chunk.id is not None)
            vector_batches.append(np.asarray(vectors, dtype=np.float32))
        combined_vectors: np.ndarray | None = None
        if vector_batches:
            combined_vectors = (
                vector_batches[0]
                if len(vector_batches) == 1
                else np.concatenate(vector_batches, axis=0)
            )
            if len(chunk_ids) != combined_vectors.shape[0]:
                raise ValueError("Embedding and chunk counts do not match")
            if (
                _dense_index is not None
                and _dense_index.d != combined_vectors.shape[1]
            ):
                raise ValueError(
                    "Embedding dimensions do not match the saved FAISS index"
                )

        active_chunk_ids = set(
            session.exec(select(Chunk.id).where(Chunk.id.is_not(None))).all()
        )
        replacement_chunk_ids = {
            int(chunk.id)
            for _, chunks, _ in valid_updates
            for chunk in chunks
            if chunk.id is not None
        }
        dense_changed = False
        if _dense_index is not None:
            retained_positions = [
                position
                for position, chunk_id in enumerate(_dense_chunk_ids)
                if (
                    chunk_id in active_chunk_ids
                    and chunk_id not in replacement_chunk_ids
                )
            ]
            if len(retained_positions) != len(_dense_chunk_ids):
                retained_ids = [
                    _dense_chunk_ids[position] for position in retained_positions
                ]
                if retained_positions:
                    retained_vectors = np.vstack(
                        [
                            _dense_index.reconstruct(position)
                            for position in retained_positions
                        ]
                    )
                    rebuilt_index = faiss.IndexFlatIP(_dense_index.d)
                    rebuilt_index.add(retained_vectors)
                    _dense_index = rebuilt_index
                else:
                    _dense_index = None
                _set_dense_chunk_ids(retained_ids)
                dense_changed = True
                logger.info(
                    "Removed stale dense vectors before indexing "
                    "(retained_vectors=%d)",
                    len(retained_ids),
                )

        if combined_vectors is not None:
            if _dense_index is None:
                _dense_index = faiss.IndexFlatIP(combined_vectors.shape[1])
            faiss_started_at = perf_counter()
            _dense_index.add(combined_vectors)
            _append_dense_chunk_ids(chunk_ids)
            logger.info(
                "Dense batch added (documents=%d, vectors=%d, elapsed_seconds=%.3f)",
                len(vector_updates),
                len(chunk_ids),
                perf_counter() - faiss_started_at,
            )
            dense_changed = True

        if dense_changed:
            persist_started_at = perf_counter()
            config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
            _persist_dense()
            logger.info(
                "Dense index persisted (vectors=%d, elapsed_seconds=%.3f)",
                len(_dense_chunk_ids),
                perf_counter() - persist_started_at,
            )
        sparse_started_at = perf_counter()
        rebuild_sparse(session)
        logger.info(
            "Sparse index rebuilt for document batch (documents=%d, "
            "elapsed_seconds=%.3f)",
            len(valid_updates),
            perf_counter() - sparse_started_at,
        )
        return {document_id for document_id, _, _ in valid_updates}


def rebuild_all(session: Session) -> None:
    global _dense_index, _dense_chunk_ids
    with _lock:
        chunks = _all_chunks(session)
        if not chunks:
            _rebuild_dense(chunks)
        elif _dense_index is not None:
            positions = {
                chunk_id: position
                for position, chunk_id in enumerate(_dense_chunk_ids)
            }
            if all(chunk.id in positions for chunk in chunks):
                vectors = np.vstack(
                    [
                        _dense_index.reconstruct(positions[int(chunk.id)])
                        for chunk in chunks
                    ]
                )
                index = faiss.IndexFlatIP(vectors.shape[1])
                index.add(vectors)
                _dense_index = index
                _set_dense_chunk_ids(
                    [int(chunk.id) for chunk in chunks]
                )
                _persist_dense()
            else:
                _rebuild_dense(chunks)
        else:
            _rebuild_dense(chunks)
        rebuild_sparse(session)


def search_dense(
    query: str, top_k: int, allowed_ids: set[int] | None = None
) -> list[int]:
    return search_dense_many([query], top_k, allowed_ids)[0]


def search_dense_many(
    queries: Sequence[str],
    top_k: int,
    allowed_ids: set[int] | None = None,
) -> list[list[int]]:
    active_queries = [query for query in queries if query]
    if not active_queries or top_k <= 0 or allowed_ids == set():
        return [[] for _ in queries]
    with _lock:
        if _dense_index is None or _dense_index.ntotal == 0:
            return [[] for _ in queries]
    query_vectors = embed_queries(active_queries)
    with _lock:
        if _dense_index is None or _dense_index.ntotal == 0:
            return [[] for _ in queries]
        search_params = None
        if allowed_ids is None:
            search_limit = min(top_k, _dense_index.ntotal)
        else:
            selected_positions = np.fromiter(
                (
                    position
                    for chunk_id in allowed_ids
                    if (position := _dense_positions_by_id.get(chunk_id))
                    is not None
                ),
                dtype=np.int64,
            )
            if selected_positions.size == 0:
                return [[] for _ in queries]
            search_limit = min(top_k, selected_positions.size)
            search_params = faiss.SearchParameters()
            search_params.sel = faiss.IDSelectorBatch(selected_positions)
        scores, indexes = _dense_index.search(
            query_vectors,
            search_limit,
            params=search_params,
        )
        results_by_query = []
        for query_scores, query_indexes in zip(scores, indexes, strict=True):
            results_by_query.append(
                [
                    _dense_chunk_ids[index]
                    for index, score in zip(
                        query_indexes, query_scores, strict=True
                    )
                    if index >= 0 and np.isfinite(score)
                ]
            )
        results_by_active_query = iter(results_by_query)
        return [
            next(results_by_active_query) if query else []
            for query in queries
        ]


def search_sparse(
    query: str, top_k: int, allowed_ids: set[int] | None = None
) -> list[int]:
    if not query or top_k <= 0 or allowed_ids == set():
        return []
    with _lock:
        if _bm25 is None:
            return []
        if allowed_ids is None:
            eligible_indexes = np.arange(len(_sparse_chunk_ids), dtype=np.int64)
            scores = np.asarray(_bm25.get_scores(_tokens(query)))
        else:
            eligible_indexes = np.fromiter(
                (
                    index
                    for index, chunk_id in enumerate(_sparse_chunk_ids)
                    if chunk_id in allowed_ids
                ),
                dtype=np.int64,
            )
            if eligible_indexes.size == 0:
                return []
            scores = np.asarray(
                _bm25.get_batch_scores(
                    _tokens(query), eligible_indexes.tolist()
                )
            )
        positive_positions = np.flatnonzero(scores > 0)
        if positive_positions.size == 0:
            return []
        if positive_positions.size > top_k:
            positive_scores = scores[positive_positions]
            cutoff = np.partition(positive_scores, -top_k)[-top_k]
            higher_positions = positive_positions[positive_scores > cutoff]
            tied_positions = positive_positions[positive_scores == cutoff]
            selected_positions = np.concatenate(
                (
                    higher_positions,
                    tied_positions[: top_k - higher_positions.size],
                )
            )
        else:
            selected_positions = positive_positions
        ranked_positions = sorted(
            selected_positions.tolist(),
            key=lambda position: (-scores[position], eligible_indexes[position]),
        )
        return [
            _sparse_chunk_ids[eligible_indexes[position]]
            for position in ranked_positions
        ]


def reciprocal_rank_fusion(
    ranked_lists: Sequence[Sequence[int]], top_k: int, rrf_k: int = config.RRF_K
) -> list[tuple[int, float]]:
    scores: dict[int, float] = {}
    for ranked_list in ranked_lists:
        for rank, chunk_id in enumerate(ranked_list, start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))[:top_k]


def diagnostics_counts() -> tuple[int, int]:
    with _lock:
        return (
            0 if _dense_index is None else int(_dense_index.ntotal),
            0 if _bm25 is None else len(_sparse_chunk_ids),
        )

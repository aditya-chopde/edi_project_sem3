import logging
from langdetect import DetectorFactory, LangDetectException, detect
from sqlmodel import Session, select

from app import config
from app.models import Chunk, Document
from app.schemas import Citation, FusedHit, QueryResponse, RetrievalDiagnostics
from app.services.indexes import (
    _tokens,
    devanagari_to_iast,
    reciprocal_rank_fusion,
    search_dense,
    search_sparse,
)
from app.services.llm import generate_answer, rewrite_query_for_sanskrit
from app.services.reranking import rerank

DetectorFactory.seed = 0
logger = logging.getLogger(__name__)

_NO_EVIDENCE = {
    "en": "No historical evidence was found for this question.",
    "hi": "इस प्रश्न के लिए कोई ऐतिहासिक साक्ष्य नहीं मिला।",
    "mr": "या प्रश्नासाठी कोणताही ऐतिहासिक पुरावा सापडला नाही.",
    "sa": "अस्य प्रश्नस्य उत्तरार्थं ऐतिहासिकं प्रमाणं न प्राप्तम्।",
}

_SANSKRIT_IAST_MARKERS = set("āīūṛṝḷṃḥṅñṭḍṇśṣ")
_SANSKRIT_DEVANAGARI_MARKERS = (
    "किमर्थं", "किम्", "कथम्", "कथं", "कुतः", "कुत्र", "कस्मात्", "अस्ति",
    "भवति", "गच्छति", "वदति", "रामः", "कर्मणि", "फलम्", "धर्मः", "वनम्", "गतः",
)
_SANSKRIT_ASCII_MARKERS = {
    "kimartham", "katham", "kutra", "kasmat", "bhavati", "gacchati",
    "vadati", "vanam", "asti", "gatah", "karmani",
}


def _source_scope_document_ids(session: Session, question: str) -> set[str] | None:
    """Limit retrieval to the named source work when the question makes it clear."""
    normalized = question.casefold()
    tokens = set(_tokens(question))
    ramayana_aliases = (
        "ramayana", "rāmāyaṇa", "rāmāyaṇam", "रामायण", "रामायणम्",
    )
    gita_aliases = (
        "bhagavad gita", "bhagavadgita", "bhagavad-gita", "bhagavadgītā",
        "gītā", "gita", "भगवद्गीता", "भगवद गीता", "गीता",
    )
    mahabharata_aliases = (
        "mahabharata", "mahābhārata", "महाभारत", "महाभारतम्",
    )

    has_rama = bool(tokens.intersection({"rama", "ram", "rāma", "राम"}))
    has_ayodhya = any(
        token.startswith(("ayodhya", "ayodhyā", "अयोध्या")) for token in tokens
    )
    if any(alias in normalized for alias in ramayana_aliases) or (
        has_rama and has_ayodhya
    ):
        work = "ramayana"
    elif any(alias in normalized for alias in gita_aliases):
        work = "gita"
    elif any(alias in normalized for alias in mahabharata_aliases):
        work = "mahabharata"
    else:
        return None

    documents = session.exec(select(Document)).all()
    if work == "ramayana":
        ayodhyakanda_query = has_rama and has_ayodhya or any(
            token.startswith(("ayodhyakanda", "ayodhyākāṇḍa", "अयोध्याकाण्ड"))
            for token in tokens
        )
        matching_documents = [
            document
            for document in documents
            if (
                document.filename.casefold().startswith(("ram_02", "ram2-3"))
                if ayodhyakanda_query
                else document.filename.casefold().startswith(("ram_", "ram2-"))
            )
        ]
    elif work == "gita":
        matching_documents = [
            document
            for document in documents
            if document.filename.casefold() == "mbh06.txt"
        ]
    else:
        matching_documents = [
            document
            for document in documents
            if document.filename.casefold().startswith("mbh")
        ]

    document_ids = {document.id for document in matching_documents}
    if not document_ids:
        logger.warning("No indexed documents matched detected source work=%s", work)
        return None
    return document_ids


def _language_name(language_code: str) -> str:
    names = {
        "en": "English",
        "hi": "Hindi",
        "mr": "Marathi",
        "sa": "Sanskrit",
    }
    normalized = language_code.strip().lower()
    if normalized in names:
        return names[normalized]
    return language_code


def _language_code(language: str) -> str:
    normalized = language.strip().lower()
    aliases = {
        "english": "en",
        "hindi": "hi",
        "marathi": "mr",
        "sanskrit": "sa",
        "संस्कृत": "sa",
    }
    if normalized in aliases:
        return aliases[normalized]
    return normalized.split("-", maxsplit=1)[0]


def _detect_language(question: str) -> str:
    if any(character in _SANSKRIT_IAST_MARKERS for character in question.casefold()):
        return "sa"
    normalized = question.casefold()
    if any(marker in normalized for marker in _SANSKRIT_DEVANAGARI_MARKERS):
        return "sa"
    if len(set(_tokens(question)).intersection(_SANSKRIT_ASCII_MARKERS)) >= 2:
        return "sa"
    try:
        detected = detect(question)
        return detected if detected in {"en", "hi", "mr"} else "en"
    except LangDetectException:
        return "en"


def answer_query(
    session: Session,
    question: str,
    requested_language: str | None,
    *,
    book_number: str | None = None,
    parvan: int | None = None,
    line_id: str | None = None,
    section_header: str | None = None,
) -> QueryResponse:
    language_code = (
        _language_code(requested_language)
        if requested_language
        else _detect_language(question)
    )
    language = _language_name(language_code)
    input_language = _language_name(_detect_language(question))
    try:
        rewritten_queries = rewrite_query_for_sanskrit(question, input_language)
    except Exception as error:
        logger.warning(
            "Sanskrit query rewrite failed (%s, status=%s); falling back to the "
            "original question",
            type(error).__name__,
            getattr(error, "status_code", getattr(error, "code", None)),
        )
        rewritten_queries = None
    if isinstance(rewritten_queries, str):
        rewritten_queries = [rewritten_queries]
    direct_queries = [question]
    if input_language == "Sanskrit":
        transliterated_query = devanagari_to_iast(question)
        if transliterated_query != question:
            direct_queries.append(transliterated_query)
    retrieval_queries = list(
        dict.fromkeys(
            direct_queries
            + [
                query.strip()
                for query in (rewritten_queries or [])
                if query.strip()
                and query.strip().casefold() != question.strip().casefold()
            ]
        )
    )

    has_filters = any(
        value is not None
        for value in (book_number, parvan, line_id, section_header)
    )
    allowed_ids: set[int] | None = None
    if has_filters:
        statement = select(Chunk)
        if book_number is not None:
            statement = statement.where(Chunk.book_number == book_number)
        if parvan is not None:
            statement = statement.where(Chunk.parvan == parvan)
        if line_id is not None:
            statement = statement.where(Chunk.line_id == line_id)
        if section_header is not None:
            statement = statement.where(Chunk.section_header == section_header)
        allowed_ids = {
            int(chunk.id)
            for chunk in session.exec(statement).all()
            if chunk.id is not None
        }
    source_document_ids = _source_scope_document_ids(session, question)
    if source_document_ids is not None:
        source_chunk_ids = {
            int(chunk_id)
            for chunk_id in session.exec(
                select(Chunk.id).where(Chunk.document_id.in_(source_document_ids))
            ).all()
            if chunk_id is not None
        }
        allowed_ids = (
            source_chunk_ids
            if allowed_ids is None
            else allowed_ids.intersection(source_chunk_ids)
        )
    dense_lists = [
        search_dense(query, config.DENSE_TOP_K, allowed_ids)
        for query in retrieval_queries
    ]
    sparse_lists = [
        search_sparse(query, config.SPARSE_TOP_K, allowed_ids)
        for query in retrieval_queries
    ]
    dense_ids = list(
        dict.fromkeys(chunk_id for hits in dense_lists for chunk_id in hits)
    )
    sparse_ids = list(
        dict.fromkeys(chunk_id for hits in sparse_lists for chunk_id in hits)
    )
    fused = reciprocal_rank_fusion(
        [*dense_lists, *sparse_lists], top_k=config.FUSED_TOP_K
    )
    fused_ids = [chunk_id for chunk_id, _ in fused]
    chunks = (
        list(session.exec(select(Chunk).where(Chunk.id.in_(fused_ids))).all())
        if fused_ids
        else []
    )
    chunks_by_id = {
        int(chunk.id): chunk for chunk in chunks if chunk.id is not None
    }
    fused_chunks = [
        chunks_by_id[chunk_id]
        for chunk_id in fused_ids
        if chunk_id in chunks_by_id
    ]
    rerank_queries = retrieval_queries
    rerank_scores: dict[int, float] = {}
    for query in rerank_queries:
        for chunk_id, score in rerank(
            query,
            fused_chunks,
            top_k=config.FUSED_TOP_K,
        ):
            rerank_scores[chunk_id] = max(
                rerank_scores.get(chunk_id, float("-inf")), score
            )
    reranked = sorted(
        rerank_scores.items(), key=lambda hit: (-hit[1], hit[0])
    )[: config.RERANKED_TOP_K]
    context_ids = [chunk_id for chunk_id, _ in reranked]
    context_chunks = [chunks_by_id[chunk_id] for chunk_id in context_ids]
    documents = (
        {
            document.id: document
            for document in session.exec(
                select(Document).where(
                    Document.id.in_(
                        {chunk.document_id for chunk in context_chunks}
                    )
                )
            ).all()
        }
        if context_chunks
        else {}
    )

    diagnostics = RetrievalDiagnostics(
        dense_hits=dense_ids,
        sparse_hits=sparse_ids,
        fused=[
            FusedHit(chunk_id=chunk_id, score=score) for chunk_id, score in fused
        ],
        reranked=[
            FusedHit(chunk_id=chunk_id, score=score)
            for chunk_id, score in reranked
        ],
        chunk_ids=context_ids,
    )
    if not context_chunks:
        return QueryResponse(
            answer=_NO_EVIDENCE.get(language_code, _NO_EVIDENCE["en"]),
            citations=[],
            used_chunk_ids=[],
            retrieval=diagnostics,
        )

    passages = []
    for chunk in context_chunks:
        document = documents.get(chunk.document_id)
        title = document.title if document else chunk.document_id
        passages.append(
            f"[chunk_db_id={chunk.id} | doc={title} | page={chunk.page_start}]\n"
            f"{chunk.text}"
        )
    generated = generate_answer(question, language, "\n\n".join(passages))
    allowed_ids = set(context_ids)
    used_ids = list(
        dict.fromkeys(
            chunk_id
            for chunk_id in generated.cited_chunk_ids
            if chunk_id in allowed_ids
        )
    )

    citations = []
    for chunk_id in used_ids:
        chunk = chunks_by_id[chunk_id]
        document = documents.get(chunk.document_id)
        if document is None:
            continue
        citations.append(
            Citation(
                chunk_db_id=chunk_id,
                document_id=document.id,
                title=document.title,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
                excerpt=chunk.text[:500],
            )
        )
    return QueryResponse(
        answer=generated.answer,
        citations=citations,
        used_chunk_ids=used_ids,
        retrieval=diagnostics,
    )

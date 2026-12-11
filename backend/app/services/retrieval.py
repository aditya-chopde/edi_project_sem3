import logging
import re
from collections.abc import Sequence
from time import perf_counter

from langdetect import DetectorFactory, LangDetectException, detect
from sqlmodel import Session, select

from app import config
from app.models import Chunk, Document
from app.schemas import (
    Citation,
    ConversationTurn,
    FusedHit,
    LlmMode,
    QueryResponse,
    RetrievalDiagnostics,
)
from app.services.indexes import (
    _tokens,
    devanagari_to_iast,
    reciprocal_rank_fusion,
    search_dense_many,
    search_sparse,
)
from app.services.llm import generate_answer, rewrite_query_for_sanskrit
from app.services.reranking import rerank

DetectorFactory.seed = 0
logger = logging.getLogger(__name__)

_NO_EVIDENCE = {
    "en": "I couldn't establish an answer to this question from the available sources.",
    "hi": "उपलब्ध स्रोतों से इस प्रश्न का उत्तर स्थापित नहीं हो सका।",
    "mr": "उपलब्ध स्रोतांवरून या प्रश्नाचे उत्तर निश्चित करता आले नाही.",
    "sa": "उपलब्धैः स्रोतैः अस्य प्रश्नस्य उत्तरं न निश्चितम्।",
    "hinglish": "Available sources se is sawaal ka jawab establish nahi ho saka.",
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
_HINGLISH_MARKERS = {
    "aap", "aur", "batao", "beta", "bhai", "chahiye", "hai", "hain",
    "ka", "kab", "kaise", "kahan", "kaun", "ke", "ki", "kyun", "kya",
    "mein", "mujhe", "nahi", "tha", "thaa", "thi", "tum", "unka", "unki",
    "unke", "uska", "uski", "uske", "yudh",
}
_HINGLISH_STRONG_MARKERS = {
    "batao", "kaise", "kahan", "kaun", "kyun", "kya", "mujhe", "yudh",
}

_GITA_NARRATOR_MARKERS = (
    "narrat",
    "who tells",
    "who spoke",
    "who is the speaker",
    "कथावाचक",
    "कौन सुनाता",
    "कौन बताता",
    "किसने सुनाई",
    "किसने सुनाया",
    "कोण सांगतो",
    "कोण कथन",
    "निवेदक",
)
_FOLLOW_UP_WORDS = {
    "he", "him", "his", "she", "her", "hers", "they", "them", "their",
    "theirs", "it", "its", "this", "that", "these", "those", "former",
    "latter",
}
_FOLLOW_UP_PHRASES = (
    "what about", "how about", "which of", "and what", "and who",
    "उसका", "उसकी", "उसके", "उसमें", "उससे", "उसने", "उनका", "उनकी",
    "उनके", "उनमें", "उनसे", "इसका", "इसकी", "इसके", "इनका", "इनकी",
    "इनके", "त्याचा", "त्याची", "त्याचे", "त्याच्या", "त्याला", "त्याने",
    "त्यांच्या", "त्यांचं", "तिचा", "तिची", "तिचे", "तिच्या", "तिला",
    "तिने", "याचा", "याची", "याचे", "याच्या", "याला", "याने", "आणि त्य",
)


def _is_follow_up_question(question: str) -> bool:
    normalized = question.casefold()
    words = set(re.findall(r"\b[\w']+\b", normalized))
    return bool(words.intersection(_FOLLOW_UP_WORDS)) or any(
        phrase in normalized for phrase in _FOLLOW_UP_PHRASES
    )


def _contextual_retrieval_query(
    question: str, history: Sequence[ConversationTurn]
) -> str | None:
    if not history or not _is_follow_up_question(question):
        return None
    prior_questions = [
        turn.content for turn in history if turn.role == "user"
    ][-3:]
    if not prior_questions:
        return None
    questions = "\n".join(prior_questions)
    return f"Recent user questions:\n{questions}\nFollow-up question: {question}"


def _prior_source_chunk_ids(
    history: Sequence[ConversationTurn],
) -> list[int]:
    return list(
        dict.fromkeys(
            chunk_id
            for turn in reversed(history)
            if turn.role == "assistant"
            for chunk_id in turn.source_chunk_ids
            if chunk_id > 0
        )
    )[:10]


def _merge_ranked_lists(rank_lists: Sequence[Sequence[int]]) -> list[int]:
    best_ranks: dict[int, int] = {}
    for ranked_list in rank_lists:
        for rank, chunk_id in enumerate(ranked_list, start=1):
            best_ranks[chunk_id] = min(
                rank, best_ranks.get(chunk_id, rank)
            )
    return sorted(best_ranks, key=lambda chunk_id: (best_ranks[chunk_id], chunk_id))


def _asks_about_dhritarashtra_narrator(question: str) -> bool:
    normalized = question.casefold()
    asks_about_narrator = any(
        marker in normalized for marker in _GITA_NARRATOR_MARKERS
    )
    asks_about_dhritarashtra = any(
        name in normalized
        for name in ("dhritarashtra", "dhṛtarāṣṭra", "धृतराष्ट्र")
    )
    return asks_about_narrator and asks_about_dhritarashtra


def _source_scope_document_ids(session: Session, question: str) -> set[str] | None:
    """Limit retrieval to a clearly named work or distinctive story characters."""
    normalized = question.casefold()
    tokens = set(_tokens(question))

    def has_token_prefix(*prefixes: str) -> bool:
        return any(token.startswith(prefixes) for token in tokens)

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
    has_hanuman = has_token_prefix("hanuman", "हनुमान")
    has_sugriva = has_token_prefix("sugriv", "sugreev", "सुग्रीव")
    has_sita = has_token_prefix("sita", "सीता")
    has_surasa = has_token_prefix("surasa", "सुरसा")
    has_lakshmana = has_token_prefix("lakshman", "lakṣmaṇ", "लक्ष्मण")
    has_ramayana_character = any(
        (has_hanuman, has_sugriva, has_sita, has_surasa, has_lakshmana)
    )
    has_ayodhya_topic = has_rama and bool(
        tokens.intersection(
            {
                "forest", "exile", "banishment", "vanavasa", "वनवास",
                "kaikeyi", "कैकेयी", "dasharatha", "दशरथ",
            }
        )
    )
    has_shakuni = has_token_prefix("shakuni", "sakuni", "शकुनि")
    has_yudhishthira = has_token_prefix(
        "yudhishthir", "yudhisthir", "युधिष्ठिर"
    )
    has_arjuna = has_token_prefix("arjun", "अर्जुन")
    has_gandiva = has_token_prefix("gandiv", "गाण्डीव", "गाण्डिव")
    has_mahabharata_character = any(
        (
            has_shakuni,
            has_yudhishthira,
            has_arjuna,
            has_gandiva,
            has_token_prefix(
                "duryodhan", "draupad", "bhishm", "bhim", "karna",
                "pandav", "kaurav", "धृतराष्ट्र", "दुर्योधन", "द्रौपदी",
            ),
        )
    )
    has_dandin = has_token_prefix("dandin", "daṇḍin", "दण्डिन", "दण्डिन्")
    has_kavyadarsa = (
        "kavyadarsa" in normalized
        or "kāvyādarśa" in normalized
        or has_token_prefix("kavyadars", "kāvyādarś", "काव्यादर्श")
    )
    if _asks_about_dhritarashtra_narrator(question) or any(
        alias in normalized for alias in gita_aliases
    ):
        work = "gita"
    elif has_dandin or has_kavyadarsa:
        work = "kavyadarsa"
    elif any(alias in normalized for alias in mahabharata_aliases):
        work = "mahabharata"
    elif (
        any(alias in normalized for alias in ramayana_aliases)
        or has_ramayana_character
        or (has_rama and (has_ayodhya or has_ayodhya_topic))
    ):
        work = "ramayana"
    elif has_mahabharata_character:
        work = "mahabharata"
    else:
        return None

    documents = session.exec(select(Document)).all()
    if work == "ramayana":
        ayodhyakanda_query = (
            has_rama and (has_ayodhya or has_ayodhya_topic)
        ) or any(
            token.startswith(("ayodhyakanda", "ayodhyākāṇḍa", "अयोध्याकाण्ड"))
            for token in tokens
        )
        kishkindhakanda_query = has_sugriva or has_token_prefix(
            "kishkindha", "kiṣkindhā", "किष्किन्धा"
        )
        sundarakanda_query = (
            has_surasa
            or has_token_prefix("sundarakanda", "सुन्दरकाण्ड")
            or (
                (has_hanuman or has_sita)
                and has_token_prefix("lanka", "laṅkā", "लंका")
            )
        )
        if ayodhyakanda_query:
            filename_prefixes = ("ram_02", "ram2-3")
        elif kishkindhakanda_query:
            filename_prefixes = ("ram_04",)
        elif sundarakanda_query:
            filename_prefixes = ("ram_05",)
        else:
            filename_prefixes = ("ram_", "ram2-")
        matching_documents = [
            document
            for document in documents
            if document.filename.casefold().startswith(filename_prefixes)
        ]
    elif work == "gita":
        matching_documents = [
            document
            for document in documents
            if document.filename.casefold() == "mbh06.txt"
            or document.filename.casefold().startswith(
                "g05_bhagavad_gita_krishna_arjuna"
            )
        ]
    elif work == "mahabharata":
        dice_specific = has_shakuni or (has_yudhishthira and has_token_prefix("dice", "द्यूत"))
        arjuna_specific = has_gandiva or has_arjuna
        if dice_specific:
            filename_prefixes = ("mbh02", "g04_mahabharata_causes")
        elif arjuna_specific:
            filename_prefixes = ("mbh06", "g05_bhagavad_gita")
        else:
            filename_prefixes = ("mbh", "g01_", "g02_", "g03_", "g04_", "g05_")
        matching_documents = [
            document
            for document in documents
            if document.filename.casefold().startswith(filename_prefixes)
        ]
    else:
        matching_documents = [
            document
            for document in documents
            if document.filename.casefold().startswith("dkavy")
        ]

    document_ids = {document.id for document in matching_documents}
    if not document_ids:
        logger.warning("No indexed documents matched detected source work=%s", work)
        return None
    return document_ids


def _expand_with_adjacent_chunks(
    session: Session, chunks: Sequence[Chunk]
) -> list[Chunk]:
    expanded = list(chunks)
    seen_ids = {chunk.id for chunk in expanded}
    for chunk in chunks[:2]:
        neighbors = session.exec(
            select(Chunk)
            .where(
                Chunk.document_id == chunk.document_id,
                Chunk.chunk_index.in_(
                    (max(0, chunk.chunk_index - 1), chunk.chunk_index + 1)
                ),
            )
            .order_by(Chunk.chunk_index)
        ).all()
        for neighbor in neighbors:
            if neighbor.id not in seen_ids:
                expanded.append(neighbor)
                seen_ids.add(neighbor.id)
    return expanded


def _gita_narrator_evidence(
    session: Session,
    question: str,
    source_document_ids: set[str] | None,
) -> list[Chunk]:
    if (
        not _asks_about_dhritarashtra_narrator(question)
        or not source_document_ids
    ):
        return []

    sanjaya_speaks = session.exec(
        select(Chunk)
        .where(
            Chunk.document_id.in_(source_document_ids),
            Chunk.text.contains("संजय उवाच"),
            Chunk.text.contains("किमकुर्वत संजय"),
        )
        .order_by(Chunk.chunk_index)
    ).first()
    if sanjaya_speaks is None or sanjaya_speaks.id is None:
        return []

    chapter_id = (
        sanjaya_speaks.line_id[:8]
        if sanjaya_speaks.line_id is not None
        else None
    )
    if chapter_id is None:
        return []
    dhritarashtra_speaks = session.exec(
        select(Chunk)
        .where(
            Chunk.document_id == sanjaya_speaks.document_id,
            Chunk.text.contains(f"{chapter_id}  धृतराष्ट्र उवाच"),
        )
        .order_by(Chunk.chunk_index)
    ).first()
    if dhritarashtra_speaks is None or dhritarashtra_speaks.id is None:
        return []
    return [dhritarashtra_speaks, sanjaya_speaks]


def _has_sanskrit_source_text(
    session: Session, source_document_ids: set[str] | None
) -> bool:
    statement = select(Chunk.line_id, Chunk.text).where(Chunk.text != "")
    if source_document_ids is not None:
        statement = statement.where(Chunk.document_id.in_(source_document_ids))
    for line_id, text in session.exec(statement.limit(32)).all():
        has_structured_id = (
            isinstance(line_id, str)
            and len(line_id) == 9
            and line_id[:8].isdigit()
            and line_id[8].isalpha()
        )
        has_devanagari = isinstance(text, str) and any(
            "\u0900" <= character <= "\u097f" for character in text
        )
        has_iast = isinstance(text, str) and any(
            character in _SANSKRIT_IAST_MARKERS
            for character in text.casefold()
        )
        if (has_structured_id and has_devanagari) or has_iast:
            return True
    return False


def _language_name(language_code: str) -> str:
    names = {
        "en": "English",
        "hi": "Hindi",
        "mr": "Marathi",
        "sa": "Sanskrit",
        "hinglish": "Hinglish",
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
    question_tokens = set(_tokens(question))
    hinglish_markers = question_tokens.intersection(_HINGLISH_MARKERS)
    if (
        len(hinglish_markers) >= 2
        or (
            bool(hinglish_markers.intersection(_HINGLISH_STRONG_MARKERS))
            and len(question_tokens) >= 3
        )
    ):
        return "hinglish"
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
    llm_mode: LlmMode = "ollama_fallback",
    conversation_history: Sequence[ConversationTurn] = (),
) -> QueryResponse:
    query_started_at = perf_counter()
    detected_language = _detect_language(question)
    language_code = (
        _language_code(requested_language)
        if requested_language
        else detected_language
    )
    language = _language_name(language_code)
    input_language = _language_name(detected_language)
    contextual_query = _contextual_retrieval_query(
        question, conversation_history
    )
    effective_history = (
        conversation_history[-6:] if contextual_query is not None else ()
    )
    prior_source_chunk_ids = (
        _prior_source_chunk_ids(effective_history)
        if contextual_query is not None
        else []
    )
    source_document_ids = _source_scope_document_ids(session, question)
    narrator_evidence = _gita_narrator_evidence(
        session, question, source_document_ids
    )
    if narrator_evidence:
        logger.info(
            "Retrieved paired Sanskrit speaker-marker evidence "
            "(chunk_ids=%s)",
            [chunk.id for chunk in narrator_evidence],
        )
        narrator_started_at = perf_counter()
        narrator_ids = [
            int(chunk.id) for chunk in narrator_evidence if chunk.id is not None
        ]
        documents = {
            document.id: document
            for document in session.exec(
                select(Document).where(
                    Document.id.in_(
                        {chunk.document_id for chunk in narrator_evidence}
                    )
                )
            ).all()
        }
        passages = []
        for chunk in narrator_evidence:
            document = documents.get(chunk.document_id)
            title = document.title if document else chunk.document_id
            passages.append(
                f"[chunk_db_id={chunk.id} | doc={title} | "
                f"page={chunk.page_start}]\n{chunk.text}"
            )
        ranked_evidence = rerank(
            "\n".join((question, "धृतराष्ट्र उवाच संजय उवाच")),
            narrator_evidence,
            top_k=len(narrator_evidence),
        )
        generated = generate_answer(
            question,
            language,
            "\n\n".join(passages),
            llm_mode,
            conversation_history=effective_history,
        )
        cited_ids = set(generated.cited_chunk_ids).intersection(narrator_ids)
        if cited_ids != set(narrator_ids):
            logger.warning(
                "LLM omitted one or more retrieved speaker-attribution citations "
                "(cited_ids=%s, required_ids=%s)",
                sorted(cited_ids),
                narrator_ids,
            )
        citations = []
        for chunk in narrator_evidence:
            if chunk.id is None:
                continue
            document = documents.get(chunk.document_id)
            if document is None:
                continue
            citations.append(
                Citation(
                    chunk_db_id=chunk.id,
                    document_id=document.id,
                    title=document.title,
                    page_start=chunk.page_start,
                    page_end=chunk.page_end,
                    excerpt=chunk.text[:500],
                )
            )
        reranked_by_id = {chunk_id: score for chunk_id, score in ranked_evidence}
        diagnostics = RetrievalDiagnostics(
            dense_hits=[],
            sparse_hits=[],
            fused=[],
            reranked=[
                FusedHit(chunk_id=chunk_id, score=reranked_by_id[chunk_id])
                for chunk_id in narrator_ids
                if chunk_id in reranked_by_id
            ],
            chunk_ids=narrator_ids,
        )
        logger.info(
            "Structured source retrieval and generation completed "
            "(retrieved_chunks=%d, cited_chunks=%d, total_seconds=%.3f)",
            len(narrator_ids),
            len(citations),
            perf_counter() - narrator_started_at,
        )
        return QueryResponse(
            answer=generated.answer,
            answer_language=language,
            citations=citations,
            used_chunk_ids=[citation.chunk_db_id for citation in citations],
            retrieval=diagnostics,
        )

    rewrite_started_at = perf_counter()
    try:
        rewritten_queries = (
            rewrite_query_for_sanskrit(
                contextual_query or question, input_language, llm_mode
            )
            if input_language == "Sanskrit"
            else None
        )
    except Exception as error:
        logger.warning(
            "Sanskrit query rewrite failed (%s, status=%s); falling back to the "
            "original question",
            type(error).__name__,
            getattr(error, "status_code", getattr(error, "code", None)),
        )
        rewritten_queries = None
    rewrite_elapsed = perf_counter() - rewrite_started_at
    if isinstance(rewritten_queries, str):
        rewritten_queries = [rewritten_queries]
    direct_queries = [question]
    if contextual_query is not None:
        direct_queries.append(contextual_query)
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
    direct_query_count = len(direct_queries)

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
    retrieval_started_at = perf_counter()
    dense_lists = search_dense_many(
        retrieval_queries, config.DENSE_TOP_K, allowed_ids
    )
    sparse_lists = [
        search_sparse(query, config.SPARSE_TOP_K, allowed_ids)
        for query in retrieval_queries
    ]
    retrieval_elapsed = perf_counter() - retrieval_started_at
    dense_ids = list(
        dict.fromkeys(chunk_id for hits in dense_lists for chunk_id in hits)
    )
    sparse_ids = list(
        dict.fromkeys(chunk_id for hits in sparse_lists for chunk_id in hits)
    )
    shared_hits = set(dense_ids).intersection(sparse_ids)
    should_check_sanskrit_source = (
        input_language != "Sanskrit"
        and (source_document_ids is not None or len(shared_hits) < 2)
    )
    if should_check_sanskrit_source and _has_sanskrit_source_text(
        session, source_document_ids
    ):
        rewrite_started_at = perf_counter()
        try:
            rewritten_queries = rewrite_query_for_sanskrit(
                contextual_query or question, input_language, llm_mode
            )
        except Exception as error:
            logger.warning(
                "Cross-language Sanskrit query rewrite failed (%s, status=%s); "
                "continuing with original retrieval results",
                type(error).__name__,
                getattr(error, "status_code", getattr(error, "code", None)),
            )
            rewritten_queries = None
        rewrite_elapsed += perf_counter() - rewrite_started_at
        if isinstance(rewritten_queries, str):
            rewritten_queries = [rewritten_queries]
        additional_queries = list(
            dict.fromkeys(
                query.strip()
                for query in (rewritten_queries or [])
                if query.strip()
                and query.strip().casefold() not in {
                    existing.casefold() for existing in retrieval_queries
                }
            )
        )
        if additional_queries:
            retrieval_queries.extend(additional_queries)
            additional_retrieval_started_at = perf_counter()
            dense_lists.extend(
                search_dense_many(
                    additional_queries, config.DENSE_TOP_K, allowed_ids
                )
            )
            sparse_lists.extend(
                search_sparse(query, config.SPARSE_TOP_K, allowed_ids)
                for query in additional_queries
            )
            retrieval_elapsed += (
                perf_counter() - additional_retrieval_started_at
            )
            dense_ids = list(
                dict.fromkeys(
                    chunk_id for hits in dense_lists for chunk_id in hits
                )
            )
            sparse_ids = list(
                dict.fromkeys(
                    chunk_id for hits in sparse_lists for chunk_id in hits
                )
            )
    fusion_started_at = perf_counter()
    direct_dense_lists = dense_lists[:direct_query_count]
    direct_sparse_lists = sparse_lists[:direct_query_count]
    rewritten_dense_lists = dense_lists[direct_query_count:]
    rewritten_sparse_lists = sparse_lists[direct_query_count:]
    rewritten_candidate_lists = (
        rewritten_sparse_lists
        if any(rewritten_sparse_lists)
        else rewritten_dense_lists
    )
    ranked_lists = [
        _merge_ranked_lists(direct_dense_lists),
        _merge_ranked_lists(direct_sparse_lists),
    ]
    rewritten_candidate_ids = _merge_ranked_lists(rewritten_candidate_lists)
    if rewritten_candidate_ids:
        ranked_lists.extend(
            [
                _merge_ranked_lists(rewritten_dense_lists),
                _merge_ranked_lists(rewritten_sparse_lists),
            ]
        )
    narrator_evidence_ids = {
        int(chunk.id) for chunk in narrator_evidence if chunk.id is not None
    }
    prior_source_ids = set(prior_source_chunk_ids)
    if narrator_evidence_ids:
        ranked_lists.append(
            [int(chunk.id) for chunk in narrator_evidence if chunk.id is not None]
        )
    all_fused = reciprocal_rank_fusion(
        ranked_lists,
        top_k=sum(len(ranked_list) for ranked_list in ranked_lists),
    )
    fused = all_fused[: config.FUSED_TOP_K]
    rewrite_candidate_limit = max(1, config.FUSED_TOP_K // 2)
    rewrite_priority_ids = set(
        rewritten_candidate_ids[:rewrite_candidate_limit]
    )
    priority_candidate_ids = (
        narrator_evidence_ids | prior_source_ids | rewrite_priority_ids
    )
    missing_evidence_ids = priority_candidate_ids.difference(
        chunk_id for chunk_id, _ in fused
    )
    if missing_evidence_ids:
        fused_scores = dict(all_fused)
        evidence_hits = [
            (
                chunk_id,
                fused_scores.get(chunk_id, 1.0 / (config.RRF_K + 1)),
            )
            for chunk_id in missing_evidence_ids
        ]
        fused = [
            *fused[: max(0, config.FUSED_TOP_K - len(evidence_hits))],
            *evidence_hits,
        ]
        fused.sort(key=lambda hit: (-hit[1], hit[0]))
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
    fusion_elapsed = perf_counter() - fusion_started_at
    rerank_started_at = perf_counter()
    rerank_query = contextual_query or question
    reranked = rerank(
        rerank_query,
        fused_chunks,
        top_k=(
            len(fused_chunks)
            if narrator_evidence_ids or rewrite_priority_ids
            else config.RERANKED_TOP_K
        ),
    )
    if narrator_evidence_ids or rewrite_priority_ids:
        evidence_scores = {
            chunk_id: score
            for chunk_id, score in reranked
            if chunk_id in (narrator_evidence_ids | rewrite_priority_ids)
        }
        other_reranked = [
            hit
            for hit in reranked
            if hit[0] not in (narrator_evidence_ids | rewrite_priority_ids)
        ]
        reranked = [
            *other_reranked[
                : max(0, config.RERANKED_TOP_K - len(evidence_scores))
            ],
            *evidence_scores.items(),
        ]
        reranked.sort(key=lambda hit: (-hit[1], hit[0]))
    rerank_elapsed = perf_counter() - rerank_started_at
    context_ids = [chunk_id for chunk_id, _ in reranked]
    context_chunks = [chunks_by_id[chunk_id] for chunk_id in context_ids]
    if source_document_ids is not None and not has_filters:
        context_chunks = _expand_with_adjacent_chunks(session, context_chunks)
        context_ids = [
            int(chunk.id) for chunk in context_chunks if chunk.id is not None
        ]
        chunks_by_id.update(
            {
                int(chunk.id): chunk
                for chunk in context_chunks
                if chunk.id is not None
            }
        )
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
        logger.info(
            "Query pipeline timing (rewrite_seconds=%.3f, retrieval_seconds=%.3f, "
            "fusion_seconds=%.3f, rerank_seconds=%.3f, generation_seconds=0.000, "
            "total_seconds=%.3f, "
            "query_variants=%d, fused=%d, reranked=%d)",
            rewrite_elapsed,
            retrieval_elapsed,
            fusion_elapsed,
            rerank_elapsed,
            perf_counter() - query_started_at,
            len(retrieval_queries),
            len(fused),
            len(reranked),
        )
        return QueryResponse(
            answer=_NO_EVIDENCE.get(language_code, _NO_EVIDENCE["en"]),
            answer_language=language,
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
    generation_started_at = perf_counter()
    generated = generate_answer(
        question,
        language,
        "\n\n".join(passages),
        llm_mode,
        conversation_history=effective_history,
    )
    generation_elapsed = perf_counter() - generation_started_at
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
    response = QueryResponse(
        answer=generated.answer,
        answer_language=language,
        citations=citations,
        used_chunk_ids=used_ids,
        retrieval=diagnostics,
    )
    logger.info(
        "Query pipeline timing (rewrite_seconds=%.3f, retrieval_seconds=%.3f, "
        "fusion_seconds=%.3f, rerank_seconds=%.3f, generation_seconds=%.3f, "
        "total_seconds=%.3f, "
        "query_variants=%d, fused=%d, reranked=%d)",
        rewrite_elapsed,
        retrieval_elapsed,
        fusion_elapsed,
        rerank_elapsed,
        generation_elapsed,
        perf_counter() - query_started_at,
        len(retrieval_queries),
        len(fused),
        len(reranked),
    )
    return response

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

# ---------------------------------------------------------------------------
# Tunables. Each can be overridden from app/config.py without touching this
# file (e.g. RERANK_POOL = 20) -- the getattr() defaults below are used otherwise.
# ---------------------------------------------------------------------------
# Candidates sent to the cross-encoder. The old code reranked only
# FUSED_TOP_K (10) candidates out of 316k chunks, which caps recall.
_DEFAULT_RERANK_POOL = 15
# Extra pool slots that are reserved (NOT forced into the final answer context).
_REWRITE_RESERVED = 6
_PRIOR_RESERVED = 4
_EXACT_ID_MAX = 3
# Weight of the first-stage (RRF) rank when blending with the cross-encoder rank.
# The cross-encoder is weak on English -> Sanskrit/IAST pairs, so we don't let it
# completely overrule hybrid retrieval. Set to 0.0 to use pure reranker order.
_FIRST_STAGE_BLEND_WEIGHT = 0.5
# If the LLM cites nothing valid, show the top reranked chunks as "retrieved
# sources" when their reranker score is at least this high (set > 1.0 to disable).
_FALLBACK_CITATION_MIN_SCORE = 0.2
_FALLBACK_CITATION_COUNT = 3

_AUTO_LANGUAGE_VALUES = {"", "auto", "automatic", "detect", "default"}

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

# Strong markers alone identify "who narrates to Dhritarashtra". The weak ones
# ("who spoke ...") are far too generic and only count when the Gita is named.
_GITA_NARRATOR_STRONG_MARKERS = (
    "narrat",
    "who tells",
    "कथावाचक",
    "कौन सुनाता",
    "कौन बताता",
    "किसने सुनाई",
    "किसने सुनाया",
    "कोण सांगतो",
    "कोण कथन",
    "निवेदक",
)
_GITA_NARRATOR_WEAK_MARKERS = ("who spoke", "who is the speaker")
_GITA_NARRATOR_MARKERS = _GITA_NARRATOR_STRONG_MARKERS + _GITA_NARRATOR_WEAK_MARKERS

_GITA_ALIASES = (
    "bhagavad gita", "bhagavadgita", "bhagavad-gita", "bhagavadgītā",
    "gītā", "gita", "भगवद्गीता", "भगवद गीता", "गीता",
)
_MAHABHARATA_ALIASES = (
    "mahabharata", "mahabharatam", "mahābhārata", "महाभारत", "महाभारतम्",
)
_RAMAYANA_ALIASES = (
    "ramayana", "rāmāyaṇa", "rāmāyaṇam", "रामायण", "रामायणम्",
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
_SHORT_FOLLOW_UP_MAX_WORDS = 12

_CONTEXT_HEADER = "Recent user questions:\n"
_CONTEXT_FOOTER = "\nFollow-up question: "

# Words that look like epic character names by prefix but are not.
_NAME_STOPLIST = {
    "sitar", "sitarist", "karnataka", "karnatak", "karnatic",
    "कर्णाटक", "कर्नाटक",
}
_LINE_ID_RE = re.compile(r"(?<![0-9A-Za-z])(\d{8}[A-Za-z])(?![0-9A-Za-z])")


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
    return f"{_CONTEXT_HEADER}{questions}{_CONTEXT_FOOTER}{question}"


def _plain_query(query: str) -> str:
    """Strip the template words so BM25/reranker don't match on 'recent', 'user',
    'questions', 'follow-up' ... which add noise to every follow-up query."""
    return query.replace(_CONTEXT_HEADER, "").replace(_CONTEXT_FOOTER, "\n")


def _rerank_query_for(question: str, contextual_query: str | None) -> str:
    # A long, self-contained question must be reranked on its own text. Prior
    # turns are only mixed in for short elliptical follow-ups ("what about his
    # son?"); otherwise they drag the cross-encoder towards the previous topic.
    if (
        contextual_query is not None
        and len(question.split()) <= _SHORT_FOLLOW_UP_MAX_WORDS
    ):
        return _plain_query(contextual_query)
    return question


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


def _contains_alias(text: str, aliases: Sequence[str]) -> bool:
    """Whole-word alias match.

    The old code used `alias in text`, so "gita" matched "digital", "agitation",
    "Gitanjali" and "sangita", silently scoping unrelated questions to the Gita.
    """
    for alias in aliases:
        escaped = re.escape(alias)
        if "\u0900" <= alias[0] <= "\u097f":
            pattern = rf"(?<![\w\u0900-\u097F]){escaped}"
        else:
            pattern = rf"(?<!\w){escaped}(?!\w)"
        if re.search(pattern, text):
            return True
    return False


def _name_hit(tokens: set[str], stems: Sequence[str]) -> bool:
    """Token starts with a known name stem and is at most a short inflection longer.

    Replaces unbounded startswith(): "karna" matched "karnataka", "sita" matched
    "sitar", "bhim" matched "bhimbetka", etc.
    """
    for token in tokens:
        if not token or token in _NAME_STOPLIST:
            continue
        slack = 3 if "\u0900" <= token[0] <= "\u097f" else 2
        for stem in stems:
            if token.startswith(stem) and len(token) <= len(stem) + slack:
                return True
    return False


def _asks_about_dhritarashtra_narrator(question: str) -> bool:
    normalized = question.casefold()
    strong = any(marker in normalized for marker in _GITA_NARRATOR_STRONG_MARKERS)
    weak = any(marker in normalized for marker in _GITA_NARRATOR_WEAK_MARKERS)
    asks_about_narrator = strong or (
        weak and _contains_alias(normalized, _GITA_ALIASES)
    )
    asks_about_dhritarashtra = any(
        name in normalized
        for name in ("dhritarashtra", "dhṛtarāṣṭra", "धृतराष्ट्र")
    )
    return asks_about_narrator and asks_about_dhritarashtra


def _source_scope_document_ids(session: Session, question: str) -> set[str] | None:
    """Limit retrieval to a clearly named work or distinctive story characters.

    Scoping is a HARD filter, so every false positive or over-narrow scope makes
    correct passages unreachable. Changes vs. the original:
      * whole-word alias matching (no more "digital" -> Gita)
      * bounded name matching (no more "Karnataka" -> Mahabharata)
      * cross-epic questions get the UNION of the works they name
      * Arjuna / Shakuni alone no longer narrow to one parvan
      * Ramayana sub-kanda scopes include the neighbouring kandas
    """
    normalized = question.casefold()
    tokens = set(_tokens(question))

    has_rama = bool(tokens.intersection({"rama", "ram", "rāma", "राम"}))
    has_ayodhya = _name_hit(tokens, ("ayodhya", "अयोध्या"))
    has_hanuman = _name_hit(tokens, ("hanuman", "हनुमान"))
    has_sugriva = _name_hit(tokens, ("sugriv", "sugreev", "सुग्रीव"))
    has_sita = _name_hit(tokens, ("sita", "सीता"))
    has_surasa = _name_hit(tokens, ("surasa", "सुरसा"))
    has_lakshmana = _name_hit(tokens, ("lakshman", "laksman", "लक्ष्मण"))
    has_ravana = _name_hit(tokens, ("ravana", "rāvaṇa", "रावण"))
    has_vali = _name_hit(tokens, ("vali", "vāli", "वालि", "वाली"))
    has_bharata = _name_hit(tokens, ("bharata", "भरत"))
    has_dasharatha = _name_hit(
        tokens, ("dasharatha", "daśaratha", "दशरथ")
    )
    has_kaikeyi = _name_hit(tokens, ("kaikeyi", "kaikeyī", "कैकेयी"))
    has_vibhishana = _name_hit(
        tokens, ("vibhishana", "vibhīṣaṇa", "विभीषण")
    )
    has_jatayu = _name_hit(tokens, ("jatayu", "jaṭāyu", "जटायु"))
    has_angada = _name_hit(tokens, ("angada", "aṅgada", "अंगद"))
    has_ramayana_character = any(
        (
            has_hanuman, has_sugriva, has_sita, has_surasa, has_lakshmana,
            has_ravana, has_vali, has_bharata, has_dasharatha, has_kaikeyi,
            has_vibhishana, has_jatayu, has_angada,
        )
    )
    has_ayodhya_topic = has_rama and bool(
        tokens.intersection(
            {
                "forest", "exile", "banishment", "vanavasa", "वनवास",
                "kaikeyi", "कैकेयी", "dasharatha", "दशरथ",
            }
        )
    )

    has_shakuni = _name_hit(tokens, ("shakuni", "sakuni", "शकुनि"))
    has_yudhishthira = _name_hit(
        tokens, ("yudhishthir", "yudhisthir", "yudhistir", "युधिष्ठिर")
    )
    has_arjuna = _name_hit(tokens, ("arjun", "अर्जुन"))
    has_gandiva = _name_hit(tokens, ("gandiv", "गाण्डीव", "गाण्डिव"))
    has_dice_topic = _name_hit(tokens, ("dice", "dyuta", "द्यूत")) or (
        "gambling" in tokens
    )
    has_gita_context = bool(
        tokens.intersection(
            {
                "krishna", "krsna", "कृष्ण", "charioteer", "battlefield",
                "kurukshetra", "kuruksetra", "कुरुक्षेत्र", "chariot",
            }
        )
    )
    has_mahabharata_character = any(
        (
            has_shakuni,
            has_yudhishthira,
            has_arjuna,
            has_gandiva,
            _name_hit(
                tokens,
                (
                    "duryodhan", "draupad", "bhishma", "bhisma", "bhima",
                    "bhimasena", "karna", "pandava", "pandav", "kaurava",
                    "kaurav", "dhritarashtra", "dhrtarastra", "धृतराष्ट्र",
                    "दुर्योधन", "द्रौपदी", "भीष्म", "भीम", "कर्ण", "पाण्डव",
                    "कौरव",
                ),
            ),
        )
    )
    has_dandin = _name_hit(tokens, ("dandin", "daṇḍin", "दण्डिन"))
    has_kavyadarsa = (
        "kavyadarsa" in normalized
        or "kāvyādarśa" in normalized
        or _name_hit(tokens, ("kavyadars", "kāvyādarś", "काव्यादर्श"))
    )

    gita_named = _asks_about_dhritarashtra_narrator(question) or _contains_alias(
        normalized, _GITA_ALIASES
    )
    mbh_named = _contains_alias(normalized, _MAHABHARATA_ALIASES)
    ramayana_wanted = (
        _contains_alias(normalized, _RAMAYANA_ALIASES)
        or has_ramayana_character
        or has_rama
    )

    # Within the Mahabharata family the original priority is kept (Gita first).
    mbh_work: str | None = None
    if gita_named:
        mbh_work = "gita"
    elif mbh_named or has_mahabharata_character:
        mbh_work = "mahabharata"
    kavyadarsa_wanted = has_dandin or has_kavyadarsa
    # "Compare Rama and Arjuna": a bare Rama plus a Mahabharata figure spans both
    # epics, so keep both in scope instead of silently dropping the Ramayana.
    if has_rama and mbh_work is not None:
        ramayana_wanted = True

    if mbh_work is None and not ramayana_wanted and not kavyadarsa_wanted:
        return None

    documents = session.exec(select(Document)).all()

    def ids_for(prefixes: tuple[str, ...]) -> set[str]:
        return {
            document.id
            for document in documents
            if document.filename.casefold().startswith(prefixes)
        }

    document_ids: set[str] = set()
    works: list[str] = []

    if ramayana_wanted:
        works.append("ramayana")
        ayodhyakanda_query = (
            has_rama and (has_ayodhya or has_ayodhya_topic)
        ) or _name_hit(
            tokens, ("ayodhyakanda", "ayodhyākāṇḍa", "अयोध्याकाण्ड")
        )
        kishkindhakanda_query = has_sugriva or _name_hit(
            tokens, ("kishkindha", "kiskindha", "किष्किन्धा")
        )
        sundarakanda_query = (
            has_surasa
            or _name_hit(tokens, ("sundarakanda", "सुन्दरकाण्ड"))
            or (
                (has_hanuman or has_sita)
                and _name_hit(tokens, ("lanka", "लंका", "लङ्का"))
            )
        )
        if ayodhyakanda_query:
            prefixes = ("ram_02", "ram2-3")
        elif kishkindhakanda_query:
            # Sugriva is central from Kishkindha through Yuddha kanda.
            prefixes = ("ram_04", "ram_05", "ram_06")
        elif sundarakanda_query:
            prefixes = ("ram_05", "ram_06")
        else:
            prefixes = ("ram_", "ram2-")
        document_ids |= ids_for(prefixes)

    if mbh_work == "gita":
        works.append("gita")
        document_ids |= {
            document.id
            for document in documents
            if document.filename.casefold() == "mbh06.txt"
            or document.filename.casefold().startswith(
                "g05_bhagavad_gita_krishna_arjuna"
            )
        }
        if mbh_named:
            document_ids |= ids_for(("mbh", "g01_", "g02_", "g03_", "g04_", "g05_"))
    elif mbh_work == "mahabharata":
        works.append("mahabharata")
        # Only narrow when the question really pins a single episode.
        dice_specific = has_dice_topic and (has_shakuni or has_yudhishthira)
        gita_specific = has_arjuna and has_gita_context
        if dice_specific:
            prefixes = ("mbh02", "g04_mahabharata_causes")
        elif gita_specific:
            prefixes = ("mbh06", "g05_bhagavad_gita")
        else:
            prefixes = ("mbh", "g01_", "g02_", "g03_", "g04_", "g05_")
        document_ids |= ids_for(prefixes)

    if kavyadarsa_wanted:
        works.append("kavyadarsa")
        document_ids |= ids_for(("dkavy",))

    if not document_ids:
        logger.warning("No indexed documents matched detected source works=%s", works)
        return None
    logger.info(
        "Source scope: works=%s documents=%d", works, len(document_ids)
    )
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


def _line_id_evidence(
    session: Session, question: str, allowed_ids: set[int] | None
) -> list[Chunk]:
    """Direct lookup for verse identifiers such as 06024047a.

    Dense search cannot match opaque IDs and BM25 only sometimes does (the
    recorded eval has Recall@5 of 0.38 dense / 0.47 sparse for these), but the
    chunk table has an indexed line_id/book_number, so exact lookup is free.
    """
    found = list(
        dict.fromkeys(match.group(1) for match in _LINE_ID_RE.finditer(question))
    )[:_EXACT_ID_MAX]
    evidence: list[Chunk] = []
    seen: set[int] = set()
    for line_id in found:
        candidates = session.exec(
            select(Chunk).where(Chunk.line_id == line_id).limit(2)
        ).all()
        if not candidates:
            candidates = session.exec(
                select(Chunk)
                .where(
                    Chunk.book_number == line_id[:2],
                    Chunk.text.contains(line_id),
                )
                .limit(2)
            ).all()
        for chunk in candidates:
            if chunk.id is None or int(chunk.id) in seen:
                continue
            if allowed_ids is not None and int(chunk.id) not in allowed_ids:
                continue
            seen.add(int(chunk.id))
            evidence.append(chunk)
    return evidence[:_EXACT_ID_MAX]


def _has_sanskrit_source_text(
    session: Session, source_document_ids: set[str] | None
) -> bool:
    base = select(Chunk.line_id, Chunk.text).where(Chunk.text != "")
    if source_document_ids is not None:
        base = base.where(Chunk.document_id.in_(source_document_ids))
    # The original sampled `.limit(32)` with no ordering, i.e. the first 32 rows of
    # the table. When those happened to be English/other-language chunks the
    # unscoped check returned False and the Sanskrit rewrite was never tried.
    # Prefer rows that carry structured verse ids (indexed column), then fall back.
    rows = session.exec(base.where(Chunk.line_id.is_not(None)).limit(8)).all()
    if not rows:
        rows = session.exec(base.limit(32)).all()
    for line_id, text in rows:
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


def _has_devanagari(text: str) -> bool:
    return any("\u0900" <= character <= "\u097f" for character in text)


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
    except LangDetectException:
        detected = None
    if detected in {"en", "hi", "mr"}:
        return detected
    # langdetect often labels Devanagari text as ne/bn/etc. Falling back to
    # English there made Hindi questions skip every non-English code path.
    if _has_devanagari(question):
        return "hi"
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
    requested = (requested_language or "").strip()
    # The UI's "Auto" option used to become the literal language code "auto".
    language_code = (
        _language_code(requested)
        if requested and requested.casefold() not in _AUTO_LANGUAGE_VALUES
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
        # Select ids only. The old `select(Chunk)` loaded the full text of every
        # matching row (up to hundreds of thousands) just to read `.id`.
        statement = select(Chunk.id)
        if book_number is not None:
            statement = statement.where(Chunk.book_number == book_number)
        if parvan is not None:
            statement = statement.where(Chunk.parvan == parvan)
        if line_id is not None:
            statement = statement.where(Chunk.line_id == line_id)
        if section_header is not None:
            statement = statement.where(Chunk.section_header == section_header)
        allowed_ids = {
            int(chunk_id)
            for chunk_id in session.exec(statement).all()
            if chunk_id is not None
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
    logger.info(
        "Retrieval scope (filters=%s, scoped_documents=%s, allowed_chunks=%s)",
        has_filters,
        None if source_document_ids is None else len(source_document_ids),
        None if allowed_ids is None else len(allowed_ids),
    )
    if allowed_ids is not None and not allowed_ids:
        # An empty allow-list must never reach the index layer, where an empty
        # set can be treated as "no filter" or "match nothing" inconsistently.
        logger.warning("Metadata filters/source scope matched zero chunks")
        return QueryResponse(
            answer=_NO_EVIDENCE.get(language_code, _NO_EVIDENCE["en"]),
            answer_language=language,
            citations=[],
            used_chunk_ids=[],
            retrieval=RetrievalDiagnostics(
                dense_hits=[], sparse_hits=[], fused=[], reranked=[], chunk_ids=[]
            ),
        )

    exact_chunks = _line_id_evidence(session, question, allowed_ids)
    exact_ids = [int(chunk.id) for chunk in exact_chunks if chunk.id is not None]

    retrieval_started_at = perf_counter()
    dense_lists = search_dense_many(
        retrieval_queries, config.DENSE_TOP_K, allowed_ids
    )
    # BM25 sees the follow-up context without the template words.
    sparse_queries = [_plain_query(query) for query in retrieval_queries]
    sparse_lists = [
        search_sparse(query, config.SPARSE_TOP_K, allowed_ids)
        for query in sparse_queries
    ]
    retrieval_elapsed = perf_counter() - retrieval_started_at
    dense_ids = list(
        dict.fromkeys(chunk_id for hits in dense_lists for chunk_id in hits)
    )
    sparse_ids = list(
        dict.fromkeys(chunk_id for hits in sparse_lists for chunk_id in hits)
    )
    # Run a source-language pass for every non-Sanskrit question when the
    # indexed corpus contains Sanskrit. This must not depend on a work scope or
    # on first-pass overlap: either can miss relevant cross-language passages
    # in otherwise unscoped documents.
    should_check_sanskrit_source = input_language != "Sanskrit"
    additional_queries: list[str] = []
    if should_check_sanskrit_source and _has_sanskrit_source_text(session, None):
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

    # ------------------------------------------------------------------
    # Fusion -> candidate pool
    # ------------------------------------------------------------------
    fusion_started_at = perf_counter()
    direct_dense_lists = dense_lists[:direct_query_count]
    direct_sparse_lists = sparse_lists[:direct_query_count]
    rewritten_dense_lists = dense_lists[direct_query_count:]
    rewritten_sparse_lists = sparse_lists[direct_query_count:]
    ranked_lists = [
        _merge_ranked_lists(direct_dense_lists),
        _merge_ranked_lists(direct_sparse_lists),
    ]
    # Keep candidates found by either source-language search path. Sparse hits
    # are useful for exact Sanskrit phrases, while dense hits often bridge
    # spelling and inflection variants.
    rewritten_candidate_ids = _merge_ranked_lists(
        [*rewritten_dense_lists, *rewritten_sparse_lists]
    )
    if rewritten_candidate_ids:
        ranked_lists.extend(
            [
                _merge_ranked_lists(rewritten_dense_lists),
                _merge_ranked_lists(rewritten_sparse_lists),
            ]
        )
    all_fused = reciprocal_rank_fusion(
        ranked_lists,
        top_k=sum(len(ranked_list) for ranked_list in ranked_lists),
    )
    fused_scores = dict(all_fused)
    first_stage_rank = {
        chunk_id: rank for rank, (chunk_id, _) in enumerate(all_fused, start=1)
    }
    pool_size = max(
        int(getattr(config, "RERANK_POOL", 0)) or 0,
        config.FUSED_TOP_K,
        config.RERANKED_TOP_K,
        _DEFAULT_RERANK_POOL,
    )
    pool_ids = [chunk_id for chunk_id, _ in all_fused[:pool_size]]
    pool_set = set(pool_ids)

    def _reserve(chunk_ids: Sequence[int]) -> None:
        for chunk_id in chunk_ids:
            if chunk_id not in pool_set:
                pool_ids.append(chunk_id)
                pool_set.add(chunk_id)

    # BUGFIX: the original replaced the *tail of the fused list* with prior-turn
    # and rewrite candidates (`fused[: FUSED_TOP_K - n] + evidence`). With 10
    # prior citations, or 5 rewrite hits, that wiped out every fresh hit, and the
    # post-rerank step then forced 5 rewrite hits into a 5-slot context. These
    # candidates now only get *extra pool slots*; the reranker still decides.
    _reserve(exact_ids)
    _reserve(rewritten_candidate_ids[:_REWRITE_RESERVED])
    _reserve(
        [
            chunk_id
            for chunk_id in prior_source_chunk_ids
            if allowed_ids is None or chunk_id in allowed_ids
        ][:_PRIOR_RESERVED]
    )
    default_fused_score = 1.0 / (config.RRF_K + 1)
    fused = [
        (chunk_id, fused_scores.get(chunk_id, default_fused_score))
        for chunk_id in pool_ids
    ]
    chunks = (
        list(session.exec(select(Chunk).where(Chunk.id.in_(pool_ids))).all())
        if pool_ids
        else []
    )
    chunks_by_id = {
        int(chunk.id): chunk for chunk in chunks if chunk.id is not None
    }
    fused_chunks = [
        chunks_by_id[chunk_id]
        for chunk_id in pool_ids
        if chunk_id in chunks_by_id
    ]
    fusion_elapsed = perf_counter() - fusion_started_at

    # ------------------------------------------------------------------
    # Rerank + blend with first-stage rank
    # ------------------------------------------------------------------
    rerank_started_at = perf_counter()
    rerank_query = _rerank_query_for(question, contextual_query)
    if additional_queries:
        rerank_query = f"{rerank_query}\n{' '.join(additional_queries)}"
    reranked_all: list[tuple[int, float]] = []
    if fused_chunks:
        try:
            reranked_all = list(
                rerank(rerank_query, fused_chunks, top_k=len(fused_chunks))
            )
        except Exception as error:
            # A reranker failure (OOM, model download, ...) should degrade to the
            # hybrid order, not turn a retrievable question into a 500.
            logger.warning(
                "Reranker failed (%s); using fused order", type(error).__name__
            )
            reranked_all = [
                (int(chunk.id), fused_scores.get(int(chunk.id), default_fused_score))
                for chunk in fused_chunks
                if chunk.id is not None
            ]
    rerank_scores = {chunk_id: score for chunk_id, score in reranked_all}
    rerank_rank = {
        chunk_id: rank for rank, (chunk_id, _) in enumerate(reranked_all, start=1)
    }
    unranked = len(all_fused) + len(reranked_all) + 1

    def _blended(chunk_id: int) -> float:
        score = 1.0 / (config.RRF_K + rerank_rank.get(chunk_id, unranked))
        score += _FIRST_STAGE_BLEND_WEIGHT / (
            config.RRF_K + first_stage_rank.get(chunk_id, unranked)
        )
        return score

    exact_in_pool = [chunk_id for chunk_id in exact_ids if chunk_id in rerank_scores]
    exact_set = set(exact_in_pool)
    others = sorted(
        (chunk_id for chunk_id in rerank_scores if chunk_id not in exact_set),
        key=lambda chunk_id: (-_blended(chunk_id), chunk_id),
    )
    final_limit = max(config.RERANKED_TOP_K, len(exact_in_pool))
    final_ids = [*exact_in_pool, *others][:final_limit]
    reranked = [(chunk_id, rerank_scores[chunk_id]) for chunk_id in final_ids]
    rerank_elapsed = perf_counter() - rerank_started_at

    context_ids = list(final_ids)
    context_chunks = [chunks_by_id[chunk_id] for chunk_id in context_ids]
    if (source_document_ids is not None or exact_ids) and not has_filters:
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
    context_id_set = set(context_ids)
    used_ids = list(
        dict.fromkeys(
            chunk_id
            for chunk_id in generated.cited_chunk_ids
            if chunk_id in context_id_set
        )
    )
    if not used_ids:
        # Retrieval succeeded but the LLM cited nothing usable (the recorded
        # query suite shows 13/26 NO_CITATIONS). Surface the strongest retrieved
        # passages as sources instead of an answer with an empty evidence panel.
        used_ids = [
            chunk_id
            for chunk_id in final_ids
            if rerank_scores.get(chunk_id, 0.0) >= _FALLBACK_CITATION_MIN_SCORE
        ][:_FALLBACK_CITATION_COUNT]
        if used_ids:
            logger.warning(
                "LLM returned no valid citations; falling back to top reranked "
                "chunks %s",
                used_ids,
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

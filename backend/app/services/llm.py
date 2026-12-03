import json
import logging
import os
import time
from dataclasses import dataclass

from google import genai
from google.genai import types

from app import config

logger = logging.getLogger(__name__)
_GEMINI_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_GEMINI_MAX_ATTEMPTS = 3


def _gemini_status_code(error: Exception) -> int | None:
    candidates = (
        getattr(error, "status_code", None),
        getattr(error, "code", None),
        getattr(getattr(error, "response", None), "status_code", None),
    )
    for candidate in candidates:
        try:
            return int(candidate)
        except (TypeError, ValueError):
            continue
    return None


SYSTEM_PROMPT = """You are an Indian historical information assistant. Answer using only the provided
historical evidence. Answer in the user's selected language. Do not invent facts, dates
or events. If the context is insufficient, say the answer cannot be verified. Cite
every factual claim using the exact chunk_db_id values shown with the supporting passage.
Never omit citations when a passage supports the answer. Preserve historical names. If sources
disagree, explain the disagreement. Source passages may be Sanskrit in Devanagari or
IAST transliteration: translate their meaning into the selected answer language when the
passage supports it. Do not refuse solely because the source and answer languages differ.
Return STRICT JSON:
{answer, citations:[{chunk_db_id, claim}]}"""

SANSKRIT_RETRIEVAL_PROMPT = """Rewrite the user's question as two concise search queries for a corpus
whose source text is Sanskrit, often written in Latin IAST transliteration and sometimes
in Devanagari. The user may ask in English, Hindi, Marathi, or Sanskrit. When the user
already asks in Sanskrit, preserve their Sanskrit terms and produce useful source variants.
Translate the topic,
actions, and reason words into Sanskrit retrieval terms; do not merely transliterate the
names and book title. Make the first query focus on the named work and people. Make the
second focus on the action, cause, and source phrases that might express it. Keep each
query short and specific; avoid generic lists of loosely related words. Include key names
and concepts in IAST, plus Devanagari when confident. Preserve explicit references.
Example for 'Why does Rama go to the forest in Ayodhyakanda?':
['Rāma Ayodhyākāṇḍa Kaikeyī Daśaratha vanam',
 'pitur vacanam pitur niyogam Kaikeyyāhaṃ pracoditaḥ dharma satya'].
Do not answer or explain. Return STRICT JSON: {queries: [string, string]}."""


@dataclass(frozen=True)
class GeneratedAnswer:
    answer: str
    cited_chunk_ids: list[int]


def _generate_content_with_retry(client, **kwargs):
    for attempt in range(_GEMINI_MAX_ATTEMPTS):
        try:
            return client.models.generate_content(**kwargs)
        except Exception as error:
            status_code = _gemini_status_code(error)
            if (
                status_code not in _GEMINI_RETRYABLE_STATUS_CODES
                or attempt + 1 >= _GEMINI_MAX_ATTEMPTS
            ):
                raise
            delay_seconds = float(2**attempt)
            logger.warning(
                "Gemini returned transient status %s; retrying in %.0f second(s) "
                "(attempt %d/%d)",
                status_code,
                delay_seconds,
                attempt + 1,
                _GEMINI_MAX_ATTEMPTS,
            )
            time.sleep(delay_seconds)


def rewrite_query_for_sanskrit(
    question: str, input_language: str
) -> list[str] | None:
    """Create a source-language retrieval query for Sanskrit/IAST documents."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return None

    client = genai.Client(api_key=api_key)
    response = _generate_content_with_retry(
        client,
        model=config.GEMINI_MODEL,
        contents=(
            f"Input language: {input_language}\n"
            f"User question: {question}"
        ),
        config=types.GenerateContentConfig(
            system_instruction=SANSKRIT_RETRIEVAL_PROMPT,
            response_mime_type="application/json",
        ),
    )
    if not response.text:
        return None
    try:
        result = json.loads(response.text)
        raw_queries = result.get("queries")
        if raw_queries is None and isinstance(result.get("query"), str):
            raw_queries = [result["query"]]
        if not isinstance(raw_queries, list):
            return None
        queries = []
        for raw_query in raw_queries:
            if not isinstance(raw_query, str):
                continue
            query = raw_query.strip()
            if (
                query
                and len(query) <= 500
                and query.casefold() != question.strip().casefold()
                and query.casefold() not in {value.casefold() for value in queries}
            ):
                queries.append(query)
            if len(queries) == 2:
                break
        return queries or None
    except (json.JSONDecodeError, KeyError, TypeError, ValueError):
        return None


def generate_answer(question: str, language: str, context: str) -> GeneratedAnswer:
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured")

    client = genai.Client(api_key=api_key)
    try:
        response = _generate_content_with_retry(
            client,
            model=config.GEMINI_MODEL,
            contents=(
                f"Selected answer language: {language}\n"
                f"Question: {question}\n\n"
                f"Historical evidence:\n{context}"
            ),
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                response_mime_type="application/json",
            ),
        )
    except Exception as error:
        raise RuntimeError("Gemini answer generation failed") from error
    if not response.text:
        raise RuntimeError("Gemini returned an empty response")
    try:
        result = json.loads(response.text)
        answer = result["answer"]
        citations = result["citations"]
        if not isinstance(answer, str) or not isinstance(citations, list):
            raise ValueError("Unexpected response fields")
        cited_ids = []
        for citation in citations:
            if not isinstance(citation, dict):
                continue
            raw_chunk_id = citation.get("chunk_db_id")
            if type(raw_chunk_id) is int:
                cited_ids.append(raw_chunk_id)
            elif isinstance(raw_chunk_id, str) and raw_chunk_id.isdecimal():
                cited_ids.append(int(raw_chunk_id))
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise RuntimeError("Gemini returned invalid answer JSON") from error
    return GeneratedAnswer(answer=answer, cited_chunk_ids=cited_ids)

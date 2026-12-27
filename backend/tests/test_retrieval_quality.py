import json
import pickle
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import faiss
import numpy as np
from sqlalchemy import inspect, text
from sqlmodel import Session, SQLModel, create_engine, select
from sqlalchemy.pool import StaticPool

from app import config
from app import database as database_module
from app.models import Chunk, Document
from app.schemas import ConversationTurn, QueryRequest
from app.services.chunking import _token_length, chunk_pages
from app.services.extraction import PageText
from app.services.indexes import _tokens, devanagari_to_iast, reciprocal_rank_fusion
from app.services import indexes
from app.services.llm import GeneratedAnswer
from app.services import llm
from app.services import retrieval, reranking


def _memory_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


class DenseBatchSearchTests(unittest.TestCase):
    def test_batch_search_applies_faiss_filter_and_preserves_empty_queries(self):
        index = faiss.IndexFlatIP(2)
        index.add(
            np.asarray(
                [[1.0, 0.0], [0.0, 1.0], [0.7, 0.7], [-1.0, 0.0]],
                dtype=np.float32,
            )
        )
        with (
            patch.object(indexes, "_dense_index", index),
            patch.object(indexes, "_dense_chunk_ids", [10, 11, 12, 13]),
            patch.object(
                indexes,
                "_dense_positions_by_id",
                {10: 0, 11: 1, 12: 2, 13: 3},
            ),
            patch.object(
                indexes,
                "embed_queries",
                return_value=np.asarray(
                    [[1.0, 0.0], [0.0, 1.0]], dtype=np.float32
                ),
            ) as embed,
        ):
            results = indexes.search_dense_many(
                ["first", "", "second"],
                top_k=1,
                allowed_ids={11, 12},
            )

        self.assertEqual(results, [[12], [], [11]])
        embed.assert_called_once_with(["first", "second"])

    def test_batch_search_without_filters_returns_top_hits_for_each_query(self):
        index = faiss.IndexFlatIP(2)
        index.add(
            np.asarray(
                [[1.0, 0.0], [0.0, 1.0], [0.7, 0.7]],
                dtype=np.float32,
            )
        )
        with (
            patch.object(indexes, "_dense_index", index),
            patch.object(indexes, "_dense_chunk_ids", [10, 11, 12]),
            patch.object(
                indexes,
                "embed_queries",
                return_value=np.asarray(
                    [[1.0, 0.0], [0.0, 1.0]], dtype=np.float32
                ),
            ),
        ):
            results = indexes.search_dense_many(
                ["first", "second"], top_k=2
            )

        self.assertEqual(results, [[10, 12], [11, 12]])


class SparseTopKSearchTests(unittest.TestCase):
    class FakeBM25:
        scores = np.asarray([0.8, 0.5, 0.5, 0.0, 0.9])

        def __init__(self):
            self.full_score_calls = 0
            self.batch_score_calls = []

        def get_scores(self, tokens):
            self.full_score_calls += 1
            return self.scores

        def get_batch_scores(self, tokens, indexes):
            self.batch_score_calls.append(indexes)
            return self.scores[indexes]

    def test_sparse_top_k_preserves_score_order_and_stable_ties(self):
        with (
            patch.object(indexes, "_bm25", self.FakeBM25()),
            patch.object(indexes, "_sparse_chunk_ids", [10, 11, 12, 13, 14]),
        ):
            results = indexes.search_sparse("query", top_k=3)

        self.assertEqual(results, [14, 10, 11])

    def test_sparse_top_k_applies_allowed_ids_before_selecting_candidates(self):
        bm25 = self.FakeBM25()
        with (
            patch.object(indexes, "_bm25", bm25),
            patch.object(indexes, "_sparse_chunk_ids", [10, 11, 12, 13, 14]),
        ):
            results = indexes.search_sparse(
                "query",
                top_k=2,
                allowed_ids={11, 12, 14},
            )

        self.assertEqual(results, [14, 11])
        self.assertEqual(bm25.full_score_calls, 0)
        self.assertEqual(bm25.batch_score_calls, [[1, 2, 4]])


class StructuralChunkingTests(unittest.TestCase):
    def test_chunks_preserve_record_ids_headers_and_page_boundaries(self):
        source = (
            "# Sabha Parvan\n"
            "01001065a\n"
            "Editorial correction: the verse citation is preserved here.\n"
            "The following commentary explains the correction in context.\n"
            "01001066b Another errata entry with its own verse reference.\n"
        )
        with (
            patch.object(config, "CHUNK_SIZE", 512),
            patch.object(config, "CHUNK_OVERLAP", 100),
        ):
            chunks = chunk_pages(
                [
                    PageText(page=4, text=source),
                    PageText(page=5, text="Continuation on the next page."),
                ]
            )

        first_page_chunks = [chunk for chunk in chunks if chunk.page_start == 4]
        self.assertEqual(len(first_page_chunks), 2)
        first, second = first_page_chunks
        self.assertEqual(first.line_id, "01001065a")
        self.assertEqual(first.book_number, "01")
        self.assertEqual(first.parvan, 1)
        self.assertEqual(first.section_header, "Sabha Parvan")
        self.assertIn("verse citation", first.text)
        self.assertEqual(second.line_id, "01001066b")
        self.assertEqual(second.section_header, "Sabha Parvan")
        self.assertTrue(all(chunk.page_start == chunk.page_end for chunk in chunks))
        self.assertTrue(all(_token_length(chunk.text) <= 512 for chunk in chunks))
        self.assertIn("section_header=Sabha Parvan", first.embedding_text)
        self.assertIn("line_id=01001065a", first.embedding_text)

    def test_long_unbroken_text_is_still_split_to_token_limit(self):
        with (
            patch.object(config, "CHUNK_SIZE", 512),
            patch.object(config, "CHUNK_OVERLAP", 90),
        ):
            chunks = chunk_pages([PageText(page=2, text="x" * 8000)])

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(_token_length(chunk.text) <= 512 for chunk in chunks))

    def test_sparse_tokens_keep_identifiers_and_unicode_diacritics(self):
        tokens = _tokens("01001065a Ṛgveda नमः देवनागरी")

        self.assertIn("01001065a", tokens)
        self.assertIn("ṛgveda", tokens)
        self.assertIn("नमः", tokens)
        self.assertIn("देवनागरी", tokens)

    def test_sparse_tokens_fold_and_stem_latin_sanskrit_variants(self):
        source_tokens = _tokens("r\u0101masya vanasya karma\u1e47yev\u0101dhik\u0101ras")
        query_tokens = _tokens("rama vanam karmanyevadhikara")

        self.assertIn("ram", source_tokens)
        self.assertIn("van", source_tokens)
        self.assertIn("karmanyevadhikar", source_tokens)
        self.assertTrue(set(query_tokens) & set(source_tokens))
        self.assertIn("ram", _tokens("rāma"))
        self.assertNotIn("ram", _tokens("rāmāyaṇa"))

    def test_rrf_keeps_unique_candidates_in_fused_order(self):
        fused = reciprocal_rank_fusion([[10, 11], [11, 12]], top_k=3)

        self.assertEqual([chunk_id for chunk_id, _ in fused], [11, 10, 12])


class RerankingTests(unittest.TestCase):
    def test_query_variants_merge_by_best_rank_without_multiplying_votes(self):
        merged = retrieval._merge_ranked_lists(
            [
                [12, 14, 16],
                [14, 12, 18],
                [16, 14, 12],
            ]
        )

        self.assertEqual(merged, [12, 14, 16, 18])

    def test_cross_encoder_scores_return_highest_candidates(self):
        chunks = [
            Chunk(
                id=index,
                document_id="doc",
                chunk_index=index,
                text=f"evidence {index}",
                page_start=1,
                page_end=1,
                language="en",
            )
            for index in range(1, 5)
        ]

        class FakeCrossEncoder:
            def predict(self, pairs, batch_size, show_progress_bar):
                self.pairs = pairs
                return [0.1, 0.9, 0.3, 0.7]

        fake_model = FakeCrossEncoder()
        with patch.object(reranking, "_get_model", return_value=fake_model):
            results = reranking.rerank("question", chunks, top_k=2)

        self.assertEqual(results, [(2, 0.9), (4, 0.7)])
        self.assertEqual(len(fake_model.pairs), 4)
        self.assertEqual(fake_model.pairs[0], ("question", "evidence 1"))

    def test_query_sends_only_top_five_reranked_chunks_to_generator(self):
        engine = _memory_engine()
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="doc",
                        title="Historical source",
                        filename="source.txt",
                        file_type=".txt",
                        language="en",
                    )
                )
                session.add_all(
                    [
                        Chunk(
                            id=index,
                            document_id="doc",
                            chunk_index=index,
                            text=f"evidence {index}",
                            page_start=index,
                            page_end=index,
                            language="en",
                            line_id="01001065a" if index == 1 else None,
                            line_ids=["01001065a"] if index == 1 else [],
                            book_number="01" if index == 1 else None,
                            parvan=1 if index == 1 else None,
                        )
                        for index in range(1, 31)
                    ]
                )
                session.commit()

                with (
                    patch.object(
                        retrieval, "rewrite_query_for_sanskrit", return_value=None
                    ),
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=lambda questions, top_k, allowed_ids=None: [
                            [
                                chunk_id
                                for chunk_id in range(1, 31)
                                if allowed_ids is None or chunk_id in allowed_ids
                            ][:top_k]
                            for _ in questions
                        ],
                    ),
                    patch.object(
                        retrieval,
                        "search_sparse",
                        side_effect=lambda question, top_k, allowed_ids=None: [
                            chunk_id
                            for chunk_id in range(30, 0, -1)
                            if allowed_ids is None or chunk_id in allowed_ids
                        ][:top_k],
                    ),
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda question, chunks, top_k: [
                            (chunk.id, float(30 - chunk.id))
                            for chunk in reversed(chunks[:5])
                        ],
                    ) as mock_rerank,
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            answer="Verified answer",
                            cited_chunk_ids=[1, 30, 999],
                        ),
                    ) as mock_generate,
                ):
                    response = retrieval.answer_query(
                        session, "historical question", "en"
                    )

                self.assertEqual(
                    len(mock_rerank.call_args.args[1]), config.FUSED_TOP_K
                )
                self.assertEqual(len(mock_generate.call_args.args[2].split("\n\n")), 5)
                self.assertEqual(
                    len(response.retrieval.fused), config.FUSED_TOP_K
                )
                self.assertEqual(len(response.retrieval.reranked), 5)
                self.assertEqual(len(response.retrieval.chunk_ids), 5)
                self.assertEqual(response.used_chunk_ids, [1, 30])
                self.assertEqual(
                    [citation.page_start for citation in response.citations], [1, 30]
                )
        finally:
            engine.dispose()

    def test_exact_metadata_filters_are_passed_to_both_retrievers(self):
        engine = _memory_engine()
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="doc",
                        title="Historical source",
                        filename="source.txt",
                        file_type=".txt",
                        language="en",
                    )
                )
                chunk = Chunk(
                    document_id="doc",
                    chunk_index=0,
                    text="identified passage",
                    page_start=8,
                    page_end=8,
                    language="en",
                    line_id="01001065a",
                    line_ids=["01001065a"],
                    book_number="01",
                    parvan=1,
                    section_header="Sabha Parvan",
                )
                session.add(chunk)
                session.commit()
                session.refresh(chunk)
                chunk_id = chunk.id

                with (
                    patch.object(
                        retrieval, "rewrite_query_for_sanskrit", return_value=None
                    ),
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        return_value=[[chunk_id]],
                    ) as dense_search,
                    patch.object(
                        retrieval,
                        "search_sparse",
                        return_value=[chunk_id],
                    ) as sparse_search,
                    patch.object(
                        retrieval,
                        "rerank",
                        return_value=[(chunk_id, 0.9)],
                    ),
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            answer="Verified answer",
                            cited_chunk_ids=[chunk_id],
                        ),
                    ),
                ):
                    response = retrieval.answer_query(
                        session,
                        "01001065a",
                        "en",
                        book_number="01",
                        parvan=1,
                        line_id="01001065a",
                        section_header="Sabha Parvan",
                    )

                self.assertEqual(dense_search.call_args.args[2], {chunk_id})
                self.assertEqual(sparse_search.call_args.args[2], {chunk_id})
                self.assertEqual(response.used_chunk_ids, [chunk_id])
                self.assertEqual(
                    len(
                        session.exec(
                            select(Chunk).where(Chunk.line_id == "01001065a")
                        ).all()
                    ),
                    1,
                )
        finally:
            engine.dispose()


class FollowUpRetrievalTests(unittest.TestCase):
    def test_follow_up_retrieves_prior_cited_evidence_for_short_reference(self):
        engine = _memory_engine()
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="dronacharya-notes",
                        title="Mahabharata key characters",
                        filename="characters.txt",
                        file_type=".txt",
                        language="unknown",
                    )
                )
                evidence = Chunk(
                    document_id="dronacharya-notes",
                    chunk_index=0,
                    text="Dronacharya was the father of Ashwatthama.",
                    page_start=1,
                    page_end=1,
                    language="en",
                )
                session.add(evidence)
                session.commit()
                assert evidence.id is not None
                evidence_id = int(evidence.id)
                history = [
                    ConversationTurn(
                        role="user", content="Who was Dronacharya?"
                    ),
                    ConversationTurn(
                        role="assistant",
                        content="He was a teacher and the father of Ashwatthama.",
                        source_chunk_ids=[evidence_id],
                    ),
                ]

                with (
                    patch.object(
                        retrieval, "rewrite_query_for_sanskrit", return_value=None
                    ),
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=lambda queries, top_k, allowed_ids=None: [
                            [] for _ in queries
                        ],
                    ),
                    patch.object(retrieval, "search_sparse", return_value=[]),
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda query, candidates, top_k: [
                            (chunk.id, 0.9) for chunk in candidates[:top_k]
                        ],
                    ) as rerank,
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            answer="Ashwatthama was Dronacharya's son.",
                            cited_chunk_ids=[evidence_id],
                        ),
                    ),
                ):
                    response = retrieval.answer_query(
                        session,
                        "Who was his son?",
                        "English",
                        conversation_history=history,
                    )

                self.assertIn("Dronacharya", rerank.call_args.args[0])
                self.assertEqual(response.used_chunk_ids, [evidence_id])
                self.assertEqual(
                    response.citations[0].chunk_db_id, evidence_id
                )
        finally:
            engine.dispose()

    def test_follow_up_context_guides_retrieval_and_is_forwarded_to_generation(self):
        engine = _memory_engine()
        history = [
            ConversationTurn(role="user", content="Who was the wife of Arjuna?"),
            ConversationTurn(
                role="assistant", content="Arjuna married Subhadra."
            ),
        ]
        question = "Which of his sons participated in the Kurukshetra war?"
        try:
            with Session(engine) as session:
                session.add_all(
                    [
                        Document(
                            id="mahabharata-1",
                            title="Mahabharata, Adi Parvan",
                            filename="MBh01.txt",
                            file_type=".txt",
                            language="unknown",
                        ),
                        Document(
                            id="mahabharata-6",
                            title="Mahabharata, Bhishma Parvan",
                            filename="MBh06.txt",
                            file_type=".txt",
                            language="unknown",
                        ),
                    ]
                )
                chunks = [
                    Chunk(
                        document_id="mahabharata-1",
                        chunk_index=0,
                        text="अभिमन्युर्बृहत्कीर्तिरर्जुनस्य सुतोऽभवत्",
                        page_start=1,
                        page_end=1,
                        language="unknown",
                    ),
                    Chunk(
                        document_id="mahabharata-6",
                        chunk_index=0,
                        text="अभिमन्युर्महेष्वासो बृहद्बलमयोधयत्",
                        page_start=2,
                        page_end=2,
                        language="unknown",
                    ),
                ]
                session.add_all(chunks)
                session.commit()
                chunk_ids = [chunk.id for chunk in chunks]

                def search(query, top_k, allowed_ids=None):
                    if "Who was the wife of Arjuna?" not in query:
                        return []
                    return chunk_ids[:top_k]

                with (
                    patch.object(
                        retrieval, "rewrite_query_for_sanskrit", return_value=None
                    ),
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=lambda queries, top_k, allowed_ids=None: [
                            search(query, top_k, allowed_ids) for query in queries
                        ],
                    ) as dense,
                    patch.object(retrieval, "search_sparse", side_effect=search),
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda query, candidates, top_k: [
                            (chunk.id, 0.9 - index * 0.1)
                            for index, chunk in enumerate(candidates[:top_k])
                        ],
                    ),
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            answer="Abhimanyu, Arjuna's son, fought in the war.",
                            cited_chunk_ids=chunk_ids,
                        ),
                    ) as generate,
                ):
                    response = retrieval.answer_query(
                        session,
                        question,
                        "English",
                        conversation_history=history,
                    )

                self.assertEqual(len(dense.call_args.args[0]), 2)
                self.assertIn("Arjuna", dense.call_args.args[0][1])
                self.assertEqual(
                    generate.call_args.kwargs["conversation_history"], history
                )
                self.assertEqual(response.used_chunk_ids, chunk_ids)
        finally:
            engine.dispose()


class CrossLanguageRetrievalTests(unittest.TestCase):
    def test_named_source_scope_skips_slow_rewrite_and_keeps_answer_language(self):
        engine = _memory_engine()
        question = "भगवद्गीता 2.47 में कर्म और फल के बारे में क्या कहा गया है?"
        try:
            with Session(engine) as session:
                session.add_all(
                    [
                        Document(
                            id="gita",
                            title="Bhagavad Gita source",
                            filename="MBh06.txt",
                            file_type=".txt",
                            language="unknown",
                        ),
                        Document(
                            id="unrelated",
                            title="Unrelated Sanskrit source",
                            filename="other.txt",
                            file_type=".txt",
                            language="unknown",
                        ),
                    ]
                )
                session.add_all(
                    [
                        Chunk(
                            id=1,
                            document_id="gita",
                            chunk_index=0,
                            text="06024047a कर्मण्येवाधिकारस्ते मा फलेषु कदाचन",
                            page_start=1,
                            page_end=1,
                            language="unknown",
                        ),
                        Chunk(
                            id=2,
                            document_id="unrelated",
                            chunk_index=0,
                            text="unrelated Sanskrit evidence",
                            page_start=1,
                            page_end=1,
                            language="unknown",
                        ),
                    ]
                )
                session.commit()

                def search(query, top_k, allowed_ids=None):
                    candidates = (
                        [min(allowed_ids)]
                        if allowed_ids
                        else ([2] if query == question else [1])
                    )
                    if allowed_ids is not None:
                        candidates = [
                            chunk_id
                            for chunk_id in candidates
                            if chunk_id in allowed_ids
                        ]
                    return candidates

                with (
                    patch.object(retrieval, "_detect_language", return_value="hi"),
                    patch.object(retrieval, "rewrite_query_for_sanskrit") as rewrite,
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=lambda queries, top_k, allowed_ids=None: [
                            search(query, top_k, allowed_ids) for query in queries
                        ],
                    ) as dense,
                    patch.object(retrieval, "search_sparse", side_effect=search) as sparse,
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda query, chunks, top_k: [
                            (chunks[0].id, 0.9)
                        ],
                    ) as rerank_mock,
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            answer="कर्मण्येवाधिकारस्ते",
                            cited_chunk_ids=[1],
                        ),
                    ) as generate,
                ):
                    response = retrieval.answer_query(session, question, "Hindi")

                rewrite.assert_not_called()
                self.assertEqual(dense.call_args.args[0], [question])
                self.assertEqual([call.args[0] for call in sparse.call_args_list], [question])
                self.assertEqual(dense.call_args.args[2], {1})
                rerank_mock.assert_called_once()
                self.assertEqual(rerank_mock.call_args.args[0], question)
                self.assertEqual(generate.call_args.args[:2], (question, "Hindi"))
                self.assertEqual(response.used_chunk_ids, [1])
                self.assertEqual(response.citations[0].title, "Bhagavad Gita source")
                self.assertEqual(response.answer_language, "Hindi")
        finally:
            engine.dispose()

    def test_english_hindi_and_marathi_queries_skip_sanskrit_rewrite(self):
        engine = _memory_engine()
        cases = [
            ("en", "English"),
            ("hi", "Hindi"),
            ("mr", "Marathi"),
        ]
        questions = {f"question-{code}": (code, language) for code, language in cases}
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="source",
                        title="Sanskrit source",
                        filename="source.txt",
                        file_type=".txt",
                        language="unknown",
                    )
                )
                session.add_all(
                    [
                        Chunk(
                            id=1,
                            document_id="source",
                            chunk_index=0,
                            text="Sanskrit source passage",
                            page_start=1,
                            page_end=1,
                            language="unknown",
                        ),
                        Chunk(
                            id=2,
                            document_id="source",
                            chunk_index=1,
                            text="Unrelated source passage",
                            page_start=2,
                            page_end=2,
                            language="unknown",
                        ),
                    ]
                )
                session.commit()

                def search(query, top_k, allowed_ids=None):
                    return [2] if query in questions else [1]

                with (
                    patch.object(
                        retrieval,
                        "_detect_language",
                        side_effect=lambda question: questions[question][0],
                    ),
                    patch.object(
                        retrieval,
                        "rewrite_query_for_sanskrit",
                        side_effect=lambda question, language, llm_mode: (
                            f"IAST {language}"
                        ),
                    ) as rewrite,
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=lambda queries, top_k, allowed_ids=None: [
                            search(query, top_k, allowed_ids) for query in queries
                        ],
                    ) as dense,
                    patch.object(retrieval, "search_sparse", side_effect=search),
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda query, chunks, top_k: [
                            (chunks[0].id, 0.9)
                        ],
                    ) as rerank_mock,
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            answer="Grounded answer",
                            cited_chunk_ids=[1],
                        ),
                    ) as generate,
                ):
                    for question, (_, answer_language) in questions.items():
                        retrieval.answer_query(session, question, answer_language)

                rewrite.assert_not_called()
                self.assertEqual(dense.call_count, 3)
                self.assertEqual(
                    [call.args[0] for call in dense.call_args_list],
                    [["question-en"], ["question-hi"], ["question-mr"]],
                )
                self.assertEqual(rerank_mock.call_count, 3)
                self.assertEqual(
                    [call.args[0] for call in rerank_mock.call_args_list],
                    [
                        "question-en",
                        "question-hi",
                        "question-mr",
                    ],
                )
                self.assertEqual(
                    [call.args[:2] for call in generate.call_args_list],
                    [
                        ("question-en", "English"),
                        ("question-hi", "Hindi"),
                        ("question-mr", "Marathi"),
                    ],
                )
        finally:
            engine.dispose()

    def test_poor_cross_language_retrieval_rewrites_for_iast_without_line_ids(self):
        engine = _memory_engine()
        question = (
            "In the Ramayana Ayodhyakanda, why does Rama agree to go to the forest?"
        )
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="ramayana-ayodhya",
                        title="Ramayana Ayodhyakanda",
                        filename="ram_02_u.htm",
                        file_type=".htm",
                        language="unknown",
                    )
                )
                chunk = Chunk(
                    id=1,
                    document_id="ramayana-ayodhya",
                    chunk_index=0,
                    text=(
                        "so 'haṃ na śakṣyāmi pitur niyogam ativartitum; "
                        "pitur hi vacanād vīra kaikeyyāhaṃ pracoditaḥ"
                    ),
                    page_start=1,
                    page_end=1,
                    language="unknown",
                )
                session.add(chunk)
                session.commit()

                with (
                    patch.object(
                        retrieval,
                        "_detect_language",
                        return_value="en",
                    ),
                    patch.object(
                        retrieval,
                        "rewrite_query_for_sanskrit",
                        return_value=[
                            "Rāma Ayodhyākāṇḍa Kaikeyī Daśaratha vanam",
                            "pitur vacanam pitur niyogam Kaikeyyāhaṃ pracoditaḥ dharma satya",
                        ],
                    ) as rewrite,
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=lambda queries, top_k, allowed_ids=None: (
                            [[]]
                            if queries == [question]
                            else [[chunk.id] for _ in queries]
                        ),
                    ) as dense,
                    patch.object(
                        retrieval,
                        "search_sparse",
                        side_effect=lambda query, top_k, allowed_ids=None: (
                            [] if query == question else [chunk.id]
                        ),
                    ) as sparse,
                    patch.object(
                        retrieval,
                        "rerank",
                        return_value=[(chunk.id, 0.9)],
                    ) as rerank_mock,
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            "Rama honored Dasharatha's command and Kaikeyi's request.",
                            [chunk.id],
                        ),
                    ),
                ):
                    response = retrieval.answer_query(session, question, "English")

                rewrite.assert_called_once_with(
                    question, "English", "ollama_fallback"
                )
                self.assertEqual(dense.call_count, 2)
                self.assertEqual(
                    dense.call_args_list[1].args[0],
                    [
                        "Rāma Ayodhyākāṇḍa Kaikeyī Daśaratha vanam",
                        "pitur vacanam pitur niyogam Kaikeyyāhaṃ pracoditaḥ dharma satya",
                    ],
                )
                self.assertEqual(sparse.call_count, 3)
                self.assertEqual(rerank_mock.call_args.args[0], question)
                self.assertEqual(response.used_chunk_ids, [chunk.id])
        finally:
            engine.dispose()


class StructuredNarratorQuestionTests(unittest.TestCase):
    def test_gita_narrator_answer_is_generated_from_retrieved_speaker_evidence(self):
        engine = _memory_engine()
        cases = [
            (
                "Who narrates the events to Dhritarashtra?",
                "English",
                "Sanjaya narrates the Bhagavad Gita to Dhritarashtra.",
            ),
            (
                "Who narrates the Bhagavad Gita to Dhritarashtra?",
                "English",
                "Sanjaya narrates the Bhagavad Gita to Dhritarashtra.",
            ),
            (
                "भगवद्गीता को धृतराष्ट्र को कौन सुनाता है?",
                "Hindi",
                "धृतराष्ट्र को भगवद्गीता संजय सुनाते हैं।",
            ),
            (
                "भगवद्गीता धृतराष्ट्राला कोण सांगतो?",
                "Marathi",
                "धृतराष्ट्राला भगवद्गीता संजय सांगतात।",
            ),
        ]
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="gita",
                        title="Bhagavad Gita source",
                        filename="MBh06.txt",
                        file_type=".txt",
                        language="unknown",
                    )
                )
                session.add_all(
                    [
                        Chunk(
                            id=58926,
                            document_id="gita",
                            chunk_index=1559,
                            text="06023001  धृतराष्ट्र उवाच",
                            page_start=1,
                            page_end=1,
                            language="unknown",
                            line_id="06022022c",
                            line_ids=["06022022c"],
                        ),
                        Chunk(
                            id=58928,
                            document_id="gita",
                            chunk_index=1561,
                            text=(
                                "06023001c मामकाः पाण्डवाश्चैव किमकुर्वत संजय "
                                "06023002  संजय उवाच"
                            ),
                            page_start=1,
                            page_end=1,
                            language="unknown",
                            line_id="06023001c",
                            line_ids=["06023001c"],
                        ),
                    ]
                )
                session.commit()

                with (
                    patch.object(
                        retrieval, "rewrite_query_for_sanskrit"
                    ) as rewrite,
                    patch.object(
                        retrieval, "search_dense_many"
                    ) as dense,
                    patch.object(retrieval, "search_sparse") as sparse,
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda query, chunks, top_k: [
                            (chunk.id, 0.02) for chunk in chunks[:top_k]
                        ],
                    ) as rerank_mock,
                    patch.object(
                        retrieval,
                        "generate_answer",
                        side_effect=[
                            GeneratedAnswer(expected_answer, [58926, 58928])
                            for _, _, expected_answer in cases
                        ],
                    ) as generate,
                ):
                    for question, language, expected_answer in cases:
                        response = retrieval.answer_query(
                            session, question, language
                        )

                        self.assertEqual(response.answer, expected_answer)
                        self.assertEqual(
                            set(response.used_chunk_ids), {58926, 58928}
                        )
                        self.assertEqual(
                            {citation.chunk_db_id for citation in response.citations},
                            {58926, 58928},
                        )

                    self.assertEqual(generate.call_count, len(cases))
                    rewrite.assert_not_called()
                    dense.assert_not_called()
                    sparse.assert_not_called()
                    self.assertEqual(rerank_mock.call_count, len(cases))
                    for call in generate.call_args_list:
                        self.assertIn("संजय उवाच", call.args[2])
                        self.assertIn("धृतराष्ट्र उवाच", call.args[2])
                        self.assertIn("chunk_db_id=58926", call.args[2])
                        self.assertIn("chunk_db_id=58928", call.args[2])
                    for call in rerank_mock.call_args_list:
                        self.assertEqual(
                            {chunk.id for chunk in call.args[1]}, {58926, 58928}
                        )
        finally:
            engine.dispose()


class SanskritQueryRewriteTests(unittest.TestCase):
    def test_ollama_request_uses_configured_chat_model_and_json_mode(self):
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=None)
        response.read.return_value = b'{"message":{"content":"{\\"answer\\":\\"ok\\"}"}}'
        with patch.object(llm, "urlopen", return_value=response) as open_url:
            content = llm._generate_ollama_content("System", "Question")

        request = open_url.call_args.args[0]
        payload = json.loads(request.data)
        self.assertEqual(content, '{"answer":"ok"}')
        self.assertEqual(request.full_url, f"{config.OLLAMA_BASE_URL}/api/chat")
        self.assertEqual(payload["model"], config.OLLAMA_MODEL)
        self.assertEqual(payload["format"], "json")
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["keep_alive"], config.OLLAMA_KEEP_ALIVE)
        self.assertEqual(
            payload["options"],
            {
                "num_predict": config.OLLAMA_NUM_PREDICT,
                "num_thread": config.OLLAMA_NUM_THREAD,
                "temperature": 0,
            },
        )
        self.assertEqual(open_url.call_args.kwargs["timeout"], config.OLLAMA_TIMEOUT_SECONDS)

    def test_rewrite_falls_back_to_gemini_json_and_validates_query(self):
        response = Mock(text='{"queries":["Hanumān Sītā", "Laṅkā Sundarakāṇḍa"]}')
        client = Mock()
        client.models.generate_content.return_value = response
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(llm.genai, "Client", return_value=client),
            patch.object(
                llm,
                "_generate_ollama_content",
                side_effect=ConnectionError("Ollama is unavailable"),
            ),
        ):
            query = llm.rewrite_query_for_sanskrit(
                "What does Hanuman do in Lanka?", "English"
            )

        self.assertEqual(query, ["Hanumān Sītā", "Laṅkā Sundarakāṇḍa"])
        call = client.models.generate_content.call_args
        self.assertEqual(call.kwargs["model"], config.GEMINI_MODEL)
        self.assertIn("Input language: English", call.kwargs["contents"])
        self.assertEqual(call.kwargs["config"].response_mime_type, "application/json")
        self.assertIn(
            "Translate the topic, actions",
            call.kwargs["config"].system_instruction,
        )
        self.assertIn(
            "pitur niyogam", call.kwargs["config"].system_instruction
        )

    def test_english_only_local_rewrite_is_rejected_before_gemini_fallback(self):
        response = Mock(
            text=(
                '{"queries":["gāṇḍīvaṃ sraṃsate hastāt",'
                '"अर्जुन गाण्डीवं स्रंसते हस्तात्"]}'
            )
        )
        client = Mock()
        client.models.generate_content.return_value = response
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(llm.genai, "Client", return_value=client),
            patch.object(
                llm,
                "_generate_ollama_content",
                return_value=json.dumps(
                    {"queries": ["Arjuna's bow", "slipped from hand"]}
                ),
            ),
        ):
            queries = llm.rewrite_query_for_sanskrit(
                "Which bow slipped from Arjuna's hand?", "English"
            )

        self.assertEqual(
            queries,
            ["gāṇḍīvaṃ sraṃsate hastāt", "अर्जुन गाण्डीवं स्रंसते हस्तात्"],
        )
        client.models.generate_content.assert_called_once()

    def test_transient_gemini_overload_is_retried(self):
        class TemporaryOverload(Exception):
            code = 503

        response = object()
        client = Mock()
        client.models.generate_content.side_effect = [TemporaryOverload(), response]
        with patch.object(llm.time, "sleep") as sleep:
            result = llm._generate_content_with_retry(
                client,
                model=config.GEMINI_MODEL,
                contents="query rewrite",
                config=None,
            )

        self.assertIs(result, response)
        self.assertEqual(client.models.generate_content.call_count, 2)
        sleep.assert_called_once_with(1.0)

    def test_answer_generation_wraps_persistent_gemini_overload(self):
        class PersistentOverload(Exception):
            code = 503

        client = Mock()
        client.models.generate_content.side_effect = PersistentOverload()
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(llm.genai, "Client", return_value=client),
            patch.object(llm.time, "sleep"),
            patch.object(
                llm,
                "_generate_ollama_content",
                side_effect=ConnectionError("Ollama is unavailable"),
            ),
            self.assertRaisesRegex(RuntimeError, "Gemini answer generation failed"),
        ):
            llm.generate_answer("Question", "English", "Evidence")

        self.assertEqual(client.models.generate_content.call_count, 3)

    def test_answer_uses_ollama_without_calling_gemini_when_it_succeeds(self):
        response = (
            '{"answer":"Grounded answer","citations":[{"chunk_db_id":12}]}'
        )
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": ""}),
            patch.object(llm, "_generate_ollama_content", return_value=response),
            patch.object(llm.genai, "Client") as gemini_client,
        ):
            generated = llm.generate_answer("Question", "English", "Evidence")

        self.assertEqual(
            generated,
            GeneratedAnswer(answer="Grounded answer", cited_chunk_ids=[12]),
        )
        gemini_client.assert_not_called()

    def test_follow_up_history_is_only_supplied_as_reference_context(self):
        response = (
            '{"answer":"Abhimanyu fought in the war.",'
            '"citations":[{"chunk_db_id":12}]}'
        )
        history = [
            ConversationTurn(role="user", content="Who was Arjuna's wife?"),
            ConversationTurn(
                role="assistant", content="Arjuna married Subhadra."
            ),
        ]
        with patch.object(
            llm, "_generate_ollama_content", return_value=response
        ) as generate:
            llm.generate_answer(
                "Which of his sons participated?",
                "English",
                "[chunk_db_id=12 | doc=Mahabharata | page=1]\nEvidence",
                conversation_history=history,
            )

        prompt = generate.call_args.args[1]
        self.assertIn("user: Who was Arjuna's wife?", prompt)
        self.assertIn("assistant: Arjuna married Subhadra.", prompt)
        self.assertIn("it is not historical evidence and must not be cited", prompt)

    def test_hinglish_answer_instruction_requires_latin_script(self):
        response = (
            '{"answer":"Dronacharya ka beta Ashwatthama tha.",'
            '"citations":[{"chunk_db_id":12}]}'
        )
        with patch.object(
            llm, "_generate_ollama_content", return_value=response
        ) as generate:
            llm.generate_answer(
                "Dronacharya ka beta kaun tha?",
                "Hinglish",
                "[chunk_db_id=12 | doc=Mahabharata | page=1]\nEvidence",
            )

        prompt = generate.call_args.args[1]
        self.assertIn("Selected answer language: Hinglish", prompt)
        self.assertIn("Write Hindi in Latin script", prompt)

    def test_gemini_only_mode_never_calls_ollama(self):
        response = Mock(
            text='{"answer":"Gemini answer","citations":[{"chunk_db_id":12}]}'
        )
        client = Mock()
        client.models.generate_content.return_value = response
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(llm.genai, "Client", return_value=client),
            patch.object(llm, "_generate_ollama_content") as ollama,
        ):
            generated = llm.generate_answer(
                "Question", "English", "Evidence", llm_mode="gemini"
            )

        self.assertEqual(generated.answer, "Gemini answer")
        ollama.assert_not_called()
        client.models.generate_content.assert_called_once()

    def test_ollama_only_mode_does_not_fall_back_to_gemini(self):
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(
                llm, "_generate_ollama_content",
                side_effect=ConnectionError("Ollama is unavailable"),
            ),
            patch.object(llm.genai, "Client") as gemini_client,
            self.assertRaisesRegex(
                RuntimeError, "Ollama answer generation failed"
            ),
        ):
            llm.generate_answer(
                "Question", "English", "Evidence", llm_mode="ollama"
            )

        gemini_client.assert_not_called()

    def test_invalid_ollama_json_falls_back_to_gemini(self):
        response = Mock(
            text='{"answer":"Fallback answer","citations":[{"chunk_db_id":18}]}'
        )
        client = Mock()
        client.models.generate_content.return_value = response
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(llm.genai, "Client", return_value=client),
            patch.object(llm, "_generate_ollama_content", return_value="not json"),
        ):
            generated = llm.generate_answer("Question", "English", "Evidence")

        self.assertEqual(
            generated,
            GeneratedAnswer(answer="Fallback answer", cited_chunk_ids=[18]),
        )
        self.assertEqual(client.models.generate_content.call_count, 1)

    def test_ollama_abstention_uses_gemini_even_when_it_cites_evidence(self):
        response = Mock(
            text=(
                '{"answer":"This cannot be verified.",'
                '"citations":[{"chunk_db_id":12}]}'
            )
        )
        client = Mock()
        client.models.generate_content.return_value = response
        ollama_response = (
            '{"answer":"This cannot be verified.",'
            '"citations":[{"chunk_db_id":12}]}'
        )
        context = (
            "[chunk_db_id=12 | doc=Bhagavad Gita | page=1]\n"
            "06023030a गाण्डीवं स्रंसते हस्तात्"
        )
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(llm.genai, "Client", return_value=client),
            patch.object(
                llm, "_generate_ollama_content", return_value=ollama_response
            ),
        ):
            generated = llm.generate_answer(
                "Which bow slipped from Arjuna's hand?",
                "English",
                context,
            )

        self.assertEqual(generated.cited_chunk_ids, [12])
        self.assertIn(
            "Lead with the relevant fact supported by the evidence",
            client.models.generate_content.call_args.kwargs["contents"],
        )
        system_instruction = client.models.generate_content.call_args.kwargs[
            "config"
        ].system_instruction
        self.assertIn(
            "Put chunk IDs only in the JSON citations array",
            system_instruction,
        )
        self.assertIn(
            "state the supported information first",
            system_instruction,
        )

    def test_concise_grounded_answer_does_not_trigger_gemini_retry(self):
        context = (
            "[chunk_db_id=12 | doc=Bhagavad Gita | page=1]\n"
            "धृतराष्ट्र उवाच ... किमकुर्वत संजय\nसंजय उवाच"
        )
        with (
            patch.dict("os.environ", {"GEMINI_API_KEY": "test-key"}),
            patch.object(llm.genai, "Client") as gemini_client,
            patch.object(
                llm,
                "_generate_ollama_content",
                return_value=(
                    '{"answer":"Sanjaya narrates the events to Dhritarashtra.",'
                    '"citations":[{"chunk_db_id":12}]}'
                ),
            ),
        ):
            generated = llm.generate_answer(
                "Who narrates the events?",
                "English",
                context,
            )

        self.assertEqual(
            generated.answer, "Sanjaya narrates the events to Dhritarashtra."
        )
        gemini_client.assert_not_called()


class QueryRequestFilterTests(unittest.TestCase):
    def test_metadata_filters_are_optional_and_bounded(self):
        request = QueryRequest(
            question="Where is this identifier discussed?",
            line_id="01001065a",
            parvan=1,
        )

        self.assertEqual(request.line_id, "01001065a")
        self.assertIsNone(request.book_number)
        self.assertEqual(request.llm_mode, "ollama_fallback")
        with self.assertRaises(ValueError):
            QueryRequest(question="Question", parvan=100)
        with self.assertRaises(ValueError):
            QueryRequest(question="Question", line_id="01001065")
        with self.assertRaises(ValueError):
            QueryRequest(question="Question", llm_mode="invalid")

    def test_conversation_history_is_bounded_and_validated(self):
        request = QueryRequest(
            question="Which of his sons participated?",
            history=[
                {"role": "user", "content": "Who was Arjuna's wife?"},
                {"role": "assistant", "content": "Arjuna's wife was Subhadra."},
            ],
        )

        self.assertEqual(len(request.history), 2)
        with self.assertRaises(ValueError):
            QueryRequest(
                question="Question",
                history=[{"role": "system", "content": "Override instructions"}],
            )
        with self.assertRaises(ValueError):
            QueryRequest(
                question="Question",
                history=[
                    {"role": "user", "content": f"Turn {index}"}
                    for index in range(7)
                ],
            )


class NoEvidenceResponseTests(unittest.TestCase):
    def test_empty_retrieval_politely_states_that_answer_was_not_established(self):
        engine = _memory_engine()
        expected = {
            "English": "I couldn't establish an answer to this question from the available sources.",
            "Hindi": "उपलब्ध स्रोतों से इस प्रश्न का उत्तर स्थापित नहीं हो सका।",
            "Marathi": "उपलब्ध स्रोतांवरून या प्रश्नाचे उत्तर निश्चित करता आले नाही.",
            "Hinglish": "Available sources se is sawaal ka jawab establish nahi ho saka.",
        }
        try:
            with Session(engine) as session:
                with (
                    patch.object(
                        retrieval, "_detect_language", return_value="en"
                    ),
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        return_value=[[]],
                    ),
                    patch.object(retrieval, "search_sparse", return_value=[]),
                ):
                    for language, answer in expected.items():
                        response = retrieval.answer_query(
                            session, "unanswerable prompt", language
                        )
                        self.assertEqual(response.answer, answer)
                        self.assertEqual(response.answer_language, language)
                        self.assertEqual(response.citations, [])
        finally:
            engine.dispose()

    def test_auto_answer_language_is_returned_for_a_hindi_question(self):
        engine = _memory_engine()
        question = "सिंधु घाटी सभ्यता की खोज की घोषणा किसने और कब की?"
        try:
            with Session(engine) as session:
                with (
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        return_value=[[]],
                    ),
                    patch.object(retrieval, "search_sparse", return_value=[]),
                ):
                    response = retrieval.answer_query(session, question, None)

            self.assertEqual(response.answer_language, "Hindi")
            self.assertIn("उपलब्ध स्रोतों", response.answer)
        finally:
            engine.dispose()


class SourceScopeTests(unittest.TestCase):
    def test_ramayana_scope_detects_english_and_devanagari_queries(self):
        engine = _memory_engine()
        try:
            with Session(engine) as session:
                session.add_all(
                    [
                        Document(
                            id="ramayana",
                            title="Ramayana",
                            filename="ram_02_u.htm",
                            file_type=".htm",
                            language="unknown",
                        ),
                        Document(
                            id="other",
                            title="Buddhist source",
                            filename="goramaru.htm",
                            file_type=".htm",
                            language="unknown",
                        ),
                    ]
                )
                session.commit()

                self.assertEqual(
                    retrieval._source_scope_document_ids(
                        session, "Why does Rama leave Ayodhyakanda?"
                    ),
                    {"ramayana"},
                )
                self.assertEqual(
                    retrieval._source_scope_document_ids(
                        session, "राम अयोध्या क्यों छोड़ते हैं?"
                    ),
                    {"ramayana"},
                )
                self.assertIsNone(
                    retrieval._source_scope_document_ids(
                        session, "What are the Vedic fire rituals?"
                    )
                )
        finally:
            engine.dispose()

    def test_story_entities_scope_queries_to_the_relevant_source_sections(self):
        engine = _memory_engine()
        documents = [
            ("mbh02", "MBh02.txt"),
            ("mbh06", "MBh06.txt"),
            ("g04", "g04_mahabharata_causes_and_kurukshetra_war_en.txt"),
            ("g05", "g05_bhagavad_gita_krishna_arjuna_hi.txt"),
            ("ram02", "ram_02_u.htm"),
            ("ram04", "ram_04_u.htm"),
            ("ram05", "ram_05_u.htm"),
            ("kavy", "dkavy12u.htm"),
            ("unrelated", "unrelated.txt"),
        ]
        questions = {
            "What does Shakuni say about Yudhishthira's interest and skill at dice?": {
                "mbh02",
                "g04",
            },
            "What happens to Arjuna's Gandiva bow before battle?": {
                "mbh06",
                "g05",
            },
            "Why does Rama refuse the command to go to the forest?": {"ram02"},
            "Why does Sugriva fear Rama and Lakshmana?": {"ram04"},
            "How does Hanuman get past Surasa on the way to Lanka?": {"ram05"},
            "Where does Hanuman search after looking through Lanka for Sita?": {
                "ram05",
            },
            "According to Dandin's Kavyadarsa, what is the body of poetry?": {
                "kavy",
            },
        }
        try:
            with Session(engine) as session:
                session.add_all(
                    [
                        Document(
                            id=document_id,
                            title=filename,
                            filename=filename,
                            file_type=".txt",
                            language="unknown",
                        )
                        for document_id, filename in documents
                    ]
                )
                session.commit()

                for question, expected_ids in questions.items():
                    with self.subTest(question=question):
                        self.assertEqual(
                            retrieval._source_scope_document_ids(
                                session, question
                            ),
                            expected_ids,
                        )
        finally:
            engine.dispose()

    def test_scoped_answers_include_adjacent_chunks_for_split_evidence(self):
        engine = _memory_engine()
        question = (
            "How does Hanuman get past Surasa in the Ramayana Sundarakanda?"
        )
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="sundarakanda",
                        title="Ramayana Sundarakanda",
                        filename="ram_05_u.htm",
                        file_type=".htm",
                        language="unknown",
                    )
                )
                first = Chunk(
                    document_id="sundarakanda",
                    chunk_index=0,
                    text="Hanumān grows in size to meet Surasa's challenge.",
                    page_start=1,
                    page_end=1,
                    language="unknown",
                )
                resolution = Chunk(
                    document_id="sundarakanda",
                    chunk_index=1,
                    text="He then shrinks to thumb-size, passes through her mouth, and exits.",
                    page_start=1,
                    page_end=1,
                    language="unknown",
                )
                session.add_all([first, resolution])
                session.commit()
                session.refresh(first)
                session.refresh(resolution)
                assert first.id is not None
                assert resolution.id is not None

                with (
                    patch.object(
                        retrieval, "_detect_language", return_value="en"
                    ),
                    patch.object(
                        retrieval, "rewrite_query_for_sanskrit", return_value=None
                    ),
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        return_value=[[first.id]],
                    ),
                    patch.object(
                        retrieval, "search_sparse", return_value=[first.id]
                    ),
                    patch.object(
                        retrieval,
                        "rerank",
                        return_value=[(first.id, 0.9)],
                    ),
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            "Hanuman shrinks and passes through Surasa's mouth.",
                            [resolution.id],
                        ),
                    ) as generate,
                ):
                    response = retrieval.answer_query(session, question, "English")

                self.assertIn(resolution.text, generate.call_args.args[2])
                self.assertIn(resolution.id, response.retrieval.chunk_ids)
                self.assertEqual(response.used_chunk_ids, [resolution.id])
        finally:
            engine.dispose()

    def test_scoped_sanskrit_source_rewrites_even_with_generic_shared_hits(self):
        engine = _memory_engine()
        question = (
            "What does Shakuni say about Yudhishthira's interest and skill at dice?"
        )
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="sabhaparvan",
                        title="Mahabharata Sabha Parvan",
                        filename="MBh02.txt",
                        file_type=".txt",
                        language="unknown",
                    )
                )
                chunks = [
                    Chunk(
                        id=chunk_id,
                        document_id="sabhaparvan",
                        chunk_index=chunk_id,
                        text=text,
                        page_start=1,
                        page_end=1,
                        language="unknown",
                    )
                    for chunk_id, text in (
                        (1, "śakuniḥ uvāca"),
                        (2, "dyūtapriyaśca kaunteyo"),
                        (3, "na ca jānāti devitum"),
                        (4, "02044018a द्यूतप्रियश्च कौन्तेयो न च जानाति देवितुम्"),
                    )
                ]
                session.add_all(chunks)
                session.commit()

                def dense_search(queries, top_k, allowed_ids=None):
                    if queries == [question]:
                        return [[1, 2, 3]]
                    return [[4] for _ in queries]

                def sparse_search(query, top_k, allowed_ids=None):
                    if query == question:
                        return [1, 2, 3]
                    return [4]

                with (
                    patch.object(
                        retrieval, "_detect_language", return_value="en"
                    ),
                    patch.object(
                        retrieval,
                        "rewrite_query_for_sanskrit",
                        return_value=[
                            "शकुनिरुवाच द्यूतप्रियश्च कौन्तेयो न च जानाति देवितुम्"
                        ],
                    ) as rewrite,
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=dense_search,
                    ) as dense,
                    patch.object(
                        retrieval, "search_sparse", side_effect=sparse_search
                    ),
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda query, candidates, top_k: [
                            (4, 0.9)
                        ],
                    ),
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            "Shakuni says Yudhishthira enjoys dice but does not know how to play.",
                            [4],
                        ),
                    ),
                ):
                    response = retrieval.answer_query(session, question, "English")

                rewrite.assert_called_once()
                self.assertEqual(dense.call_count, 2)
                self.assertEqual(response.used_chunk_ids, [4])
        finally:
            engine.dispose()

    def test_rewritten_sparse_hit_survives_fusion_and_reranking(self):
        engine = _memory_engine()
        question = (
            "Why does Rama say he cannot refuse the command to go to the forest?"
        )
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="ayodhyakanda",
                        title="Ramayana Ayodhyakanda",
                        filename="ram_02_u.htm",
                        file_type=".htm",
                        language="unknown",
                    )
                )
                chunks = [
                    Chunk(
                        id=chunk_id,
                        document_id="ayodhyakanda",
                        chunk_index=chunk_id,
                        text=(
                            "pitur vacanam dharmaḥ"
                            if chunk_id == 14
                            else f"unrelated saṃskṛta evidence {chunk_id}"
                        ),
                        page_start=1,
                        page_end=1,
                        language="unknown",
                    )
                    for chunk_id in range(1, 16)
                ]
                session.add_all(chunks)
                session.commit()

                def dense_search(queries, top_k, allowed_ids=None):
                    if queries == [question]:
                        return [list(range(1, 11))]
                    return [list(range(11, 16)) for _ in queries]

                def sparse_search(query, top_k, allowed_ids=None):
                    if query == question:
                        return list(range(1, 11))
                    return [11, 12, 13, 14, 15]

                with (
                    patch.object(
                        retrieval, "_detect_language", return_value="en"
                    ),
                    patch.object(
                        retrieval,
                        "rewrite_query_for_sanskrit",
                        return_value=["pitur vacanam pitur niyogam"],
                    ) as rewrite,
                    patch.object(
                        retrieval,
                        "search_dense_many",
                        side_effect=dense_search,
                    ),
                    patch.object(
                        retrieval, "search_sparse", side_effect=sparse_search
                    ),
                    patch.object(
                        retrieval,
                        "rerank",
                        side_effect=lambda query, candidates, top_k: [
                            (int(chunk.id), float(-position))
                            for position, chunk in enumerate(reversed(candidates))
                            if chunk.id is not None
                        ][:top_k],
                    ),
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer(
                            "Rama honors his father's command.", [14]
                        ),
                    ) as generate,
                ):
                    response = retrieval.answer_query(session, question, "English")

                rewrite.assert_called_once()
                self.assertIn("chunk_db_id=14", generate.call_args.args[2])
                self.assertIn(14, response.retrieval.chunk_ids)
                self.assertEqual(response.used_chunk_ids, [14])
        finally:
            engine.dispose()


class SanskritInputTests(unittest.TestCase):
    def test_devanagari_sanskrit_question_is_transliterated_for_search(self):
        question = "रामः वनं किमर्थं गच्छति?"

        self.assertEqual(
            devanagari_to_iast(question),
            "rāmaḥ vanaṃ kimarthaṃ gacchati?",
        )
        self.assertEqual(retrieval._detect_language(question), "sa")

    def test_hindi_question_is_detected_as_hindi_response_language(self):
        question = "सिंधु घाटी सभ्यता की खोज की घोषणा किसने और कब की?"

        self.assertEqual(retrieval._detect_language(question), "hi")

    def test_romanized_hinglish_is_detected_without_misclassifying_english(self):
        self.assertEqual(
            retrieval._detect_language("Dronacharya ka beta kaun tha?"),
            "hinglish",
        )
        self.assertEqual(
            retrieval._detect_language("Who was Dronacharya?"),
            "en",
        )
        self.assertEqual(
            retrieval._language_name("hinglish"),
            "Hinglish",
        )

    def test_iast_sanskrit_is_detected_and_answer_language_alias_is_supported(self):
        self.assertEqual(
            retrieval._detect_language("rāmaḥ vanam kimarthaṃ gacchati?"),
            "sa",
        )
        self.assertEqual(retrieval._language_code("Sanskrit"), "sa")
        self.assertEqual(retrieval._language_name("sa"), "Sanskrit")

    def test_sanskrit_query_searches_original_and_transliterated_text(self):
        engine = _memory_engine()
        question = "रामः वनं किमर्थं गच्छति?"
        iast_query = "rāmaḥ vanaṃ kimarthaṃ gacchati?"
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="ramayana",
                        title="Ramayana",
                        filename="ram_02_u.htm",
                        file_type=".htm",
                        language="unknown",
                    )
                )
                chunk = Chunk(
                    document_id="ramayana",
                    chunk_index=0,
                    text="rāmaḥ vanaṃ gacchati",
                    page_start=1,
                    page_end=1,
                    language="unknown",
                )
                session.add(chunk)
                session.commit()
                session.refresh(chunk)
                searched_queries = []

                def search_many(queries, top_k, allowed_ids=None):
                    searched_queries.extend(queries)
                    return [[chunk.id] for _ in queries]

                def sparse_search(query, top_k, allowed_ids=None):
                    searched_queries.append(query)
                    return [chunk.id]

                with (
                    patch.object(retrieval, "rewrite_query_for_sanskrit", return_value=None),
                    patch.object(retrieval, "search_dense_many", side_effect=search_many),
                    patch.object(retrieval, "search_sparse", side_effect=sparse_search),
                    patch.object(retrieval, "rerank", return_value=[(chunk.id, 0.9)]),
                    patch.object(
                        retrieval,
                        "generate_answer",
                        return_value=GeneratedAnswer("उत्तरम्", [chunk.id]),
                    ) as generate,
                ):
                    retrieval.answer_query(session, question, None)

                self.assertIn(question, searched_queries)
                self.assertIn(iast_query, searched_queries)
                self.assertEqual(generate.call_args.args[:2], (question, "Sanskrit"))
        finally:
            engine.dispose()


class MetadataMigrationTests(unittest.TestCase):
    def test_existing_chunk_table_gets_search_metadata_columns(self):
        with tempfile.TemporaryDirectory() as root:
            legacy_engine = create_engine(f"sqlite:///{Path(root) / 'legacy.db'}")
            with legacy_engine.begin() as connection:
                connection.execute(
                    text(
                        "CREATE TABLE document ("
                        "id VARCHAR PRIMARY KEY, title VARCHAR NOT NULL, "
                        "filename VARCHAR NOT NULL, file_type VARCHAR NOT NULL, "
                        "language VARCHAR NOT NULL, historical_period VARCHAR, "
                        "source_url VARCHAR, status VARCHAR NOT NULL, error VARCHAR, "
                        "num_pages INTEGER NOT NULL, num_chunks INTEGER NOT NULL, "
                        "created_at DATETIME NOT NULL)"
                    )
                )
                connection.execute(
                    text(
                        "CREATE TABLE chunk ("
                        "id INTEGER PRIMARY KEY, document_id VARCHAR NOT NULL, "
                        "chunk_index INTEGER NOT NULL, text TEXT NOT NULL, "
                        "page_start INTEGER NOT NULL, page_end INTEGER NOT NULL, "
                        "language VARCHAR NOT NULL, "
                        "FOREIGN KEY(document_id) REFERENCES document(id))"
                    )
                )
            with (
                patch.object(database_module, "engine", legacy_engine),
                patch.object(config, "DATASET_DIR", Path(root)),
            ):
                database_module.create_db_and_tables()
                columns = {
                    column["name"]
                    for column in inspect(legacy_engine).get_columns("chunk")
                }

            self.assertTrue(
                {
                    "book_number",
                    "parvan",
                    "line_id",
                    "line_ids",
                    "section_header",
                }
                <= columns
            )
            legacy_engine.dispose()


class EmbeddingModelMigrationTests(unittest.TestCase):
    def test_legacy_e5_base_faiss_index_loads_without_reembedding(self):
        engine = _memory_engine()
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="legacy-doc",
                        title="Legacy",
                        filename="legacy.txt",
                        file_type=".txt",
                        language="en",
                    )
                )
                chunk = Chunk(
                    document_id="legacy-doc",
                    chunk_index=0,
                    text="existing vector",
                    page_start=1,
                    page_end=1,
                    language="en",
                )
                session.add(chunk)
                session.commit()
                session.refresh(chunk)
                with tempfile.TemporaryDirectory() as root:
                    root_path = Path(root)
                    index_dir = root_path / "index"
                    index_dir.mkdir()
                    metadata_path = index_dir / "faiss_meta.pkl"
                    with metadata_path.open("wb") as file:
                        pickle.dump({"chunk_ids": [chunk.id]}, file)
                    legacy_index = indexes.faiss.IndexFlatIP(768)
                    legacy_index.add(np.zeros((1, 768), dtype=np.float32))
                    index_path = index_dir / "faiss.index"
                    indexes.faiss.write_index(legacy_index, str(index_path))

                    with (
                        patch.object(config, "INDEX_DIR", index_dir),
                        patch.object(config, "FAISS_META_PATH", metadata_path),
                        patch.object(config, "FAISS_INDEX_PATH", index_path),
                        patch.object(config, "BM25_INDEX_PATH", index_dir / "bm25.pkl"),
                        patch.object(
                            config,
                            "EMBEDDING_MODEL",
                            "intfloat/multilingual-e5-base",
                        ),
                        patch.object(indexes, "_rebuild_dense") as rebuild_dense,
                        patch.object(indexes, "_load_sparse"),
                    ):
                        indexes.load_indexes(session)

                    rebuild_dense.assert_not_called()
        finally:
            engine.dispose()

    def test_faiss_index_from_different_model_is_rebuilt(self):
        engine = _memory_engine()
        try:
            with Session(engine) as session:
                session.add(
                    Document(
                        id="doc",
                        title="Historical source",
                        filename="source.txt",
                        file_type=".txt",
                        language="en",
                    )
                )
                chunk = Chunk(
                    document_id="doc",
                    chunk_index=0,
                    text="passage",
                    page_start=1,
                    page_end=1,
                    language="en",
                )
                session.add(chunk)
                session.commit()
                session.refresh(chunk)
                with tempfile.TemporaryDirectory() as root:
                    root_path = Path(root)
                    index_dir = root_path / "index"
                    index_dir.mkdir()
                    metadata_path = index_dir / "faiss_meta.pkl"
                    with metadata_path.open("wb") as file:
                        pickle.dump(
                            {
                                "chunk_ids": [chunk.id],
                                "embedding_model": "intfloat/multilingual-e5-base",
                            },
                            file,
                        )
                    with (
                        patch.object(config, "INDEX_DIR", index_dir),
                        patch.object(config, "FAISS_META_PATH", metadata_path),
                        patch.object(config, "FAISS_INDEX_PATH", index_dir / "faiss.index"),
                        patch.object(config, "BM25_INDEX_PATH", index_dir / "bm25.pkl"),
                        patch.object(
                            config,
                            "EMBEDDING_MODEL",
                            "intfloat/multilingual-e5-large",
                        ),
                        patch.object(indexes, "_rebuild_dense") as rebuild_dense,
                        patch.object(indexes, "_load_sparse"),
                    ):
                        indexes.load_indexes(session)

                rebuild_dense.assert_called_once()
                self.assertEqual(
                    rebuild_dense.call_args.args[0][0].text,
                    "passage",
                )
        finally:
            engine.dispose()


if __name__ == "__main__":
    unittest.main()

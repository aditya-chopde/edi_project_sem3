import math
import sqlite3

from scripts.build_eval_dataset import build_dataset
from scripts.run_eval_v2 import _metrics


def test_build_dataset_is_deterministic_and_excludes_failed_documents(tmp_path):
    database_path = tmp_path / "evaluation.db"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE document (id TEXT PRIMARY KEY, title TEXT, status TEXT);
            CREATE TABLE chunk (
                id INTEGER PRIMARY KEY,
                document_id TEXT,
                line_id TEXT,
                line_ids TEXT
            );
            INSERT INTO document VALUES ('doc-1', 'MBh01', 'indexed');
            INSERT INTO document VALUES ('doc-2', 'MBh02', 'indexed');
            INSERT INTO document VALUES ('doc-failed', 'failed', 'failed');
            INSERT INTO chunk VALUES (
                1, 'doc-1', '01001001a', '["01001001a"]'
            );
            INSERT INTO chunk VALUES (
                2, 'doc-2', '02001001a', '["02001001a"]'
            );
            INSERT INTO chunk VALUES (
                3, 'doc-failed', '03001001a', '["03001001a"]'
            );
            """
        )

    first = build_dataset(database_path, sample_count=2, seed=7)
    second = build_dataset(database_path, sample_count=2, seed=7)

    assert first == second
    assert first["identifier_document_count"] == 2
    assert {item["document_id"] for item in first["questions"]} == {
        "doc-1",
        "doc-2",
    }


def test_retrieval_metrics_use_expected_rank_and_fixed_precision_denominator():
    metrics = _metrics([4, 8, 2, 9, 5], {8})

    assert metrics["recall_at_5"] == 1
    assert metrics["precision_at_5"] == 0.2
    assert metrics["mrr_at_5"] == 0.5
    assert metrics["mrr_at_30"] == 0.5
    assert math.isclose(metrics["ndcg_at_5"], 1 / math.log2(3))
    assert metrics["hit_at_5"] == 1


def test_retrieval_metrics_report_zero_when_relevant_chunk_is_not_retrieved():
    metrics = _metrics([4, 8, 2], {11})

    assert metrics == {
        "recall_at_5": 0,
        "precision_at_5": 0,
        "mrr_at_5": 0,
        "mrr_at_30": 0,
        "ndcg_at_5": 0,
        "hit_at_5": 0,
    }

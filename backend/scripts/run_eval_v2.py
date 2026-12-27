"""Run retrieval-only evaluation without calling any answer-generation model."""

import argparse
import hashlib
import json
import statistics
from pathlib import Path
from time import perf_counter
from typing import Any

import numpy as np
from sqlmodel import Session, select

from app import config
from app.database import engine
from app.models import Chunk
from app.services.indexes import (
    load_indexes,
    reciprocal_rank_fusion,
    search_dense,
    search_sparse,
)
from app.services.reranking import rerank

DEFAULT_DATASET = (
    config.DATASET_DIR / "evaluation" / "eval_dataset_identifier_en.json"
)
DEFAULT_OUTPUT = (
    config.DATASET_DIR / "evaluation" / "eval_results_identifier_en.json"
)
BASE_STAGES = ("dense", "sparse", "fused")
RERANKED_STAGE = "reranked"


def _metrics(ranked_ids: list[int], relevant_ids: set[int], k: int = 5) -> dict[str, float]:
    top_ids = ranked_ids[:k]
    relevant_ranks = [
        rank
        for rank, chunk_id in enumerate(ranked_ids, start=1)
        if chunk_id in relevant_ids
    ]
    hits = sum(chunk_id in relevant_ids for chunk_id in top_ids)
    dcg = sum(
        1.0 / np.log2(rank + 1)
        for rank, chunk_id in enumerate(top_ids, start=1)
        if chunk_id in relevant_ids
    )
    ideal_hits = min(len(relevant_ids), k)
    idcg = sum(1.0 / np.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    return {
        "recall_at_5": hits / len(relevant_ids),
        "precision_at_5": hits / k,
        "mrr_at_5": next(
            (1.0 / rank for rank in relevant_ranks if rank <= k), 0.0
        ),
        "mrr_at_30": next(
            (1.0 / rank for rank in relevant_ranks if rank <= 30), 0.0
        ),
        "ndcg_at_5": dcg / idcg if idcg else 0.0,
        "hit_at_5": float(hits > 0),
    }


def _evaluate_question(
    session: Session, question: dict[str, Any], include_reranking: bool
) -> dict[str, Any]:
    query = question["question"]
    relevant_ids = {int(chunk_id) for chunk_id in question["relevant_chunk_ids"]}
    timings: dict[str, float] = {}
    total_started = perf_counter()

    started = perf_counter()
    dense_ids = search_dense(query, config.DENSE_TOP_K)
    timings["dense_ms"] = (perf_counter() - started) * 1000

    started = perf_counter()
    sparse_ids = search_sparse(query, config.SPARSE_TOP_K)
    timings["sparse_ms"] = (perf_counter() - started) * 1000

    started = perf_counter()
    fused_hits = reciprocal_rank_fusion(
        [dense_ids, sparse_ids],
        top_k=config.FUSED_TOP_K,
        rrf_k=config.RRF_K,
    )
    fused_ids = [chunk_id for chunk_id, _ in fused_hits]
    chunks = (
        session.exec(select(Chunk).where(Chunk.id.in_(fused_ids))).all()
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
    timings["fusion_ms"] = (perf_counter() - started) * 1000

    reranked_ids: list[int] = []
    if include_reranking:
        started = perf_counter()
        reranked_hits = rerank(
            query,
            fused_chunks,
            top_k=config.RERANKED_TOP_K,
        )
        reranked_ids = [chunk_id for chunk_id, _ in reranked_hits]
        timings["rerank_ms"] = (perf_counter() - started) * 1000
    timings["total_ms"] = (perf_counter() - total_started) * 1000

    ranked_by_stage = {
        "dense": dense_ids,
        "sparse": sparse_ids,
        "fused": fused_ids,
    }
    if include_reranking:
        ranked_by_stage[RERANKED_STAGE] = reranked_ids
    return {
        "id": question["id"],
        "line_id": question["line_id"],
        "document_id": question["document_id"],
        "document_title": question["document_title"],
        "relevant_chunk_ids": sorted(relevant_ids),
        "retrieved_chunk_ids": ranked_by_stage,
        "metrics": {
            stage: _metrics(ranked, relevant_ids)
            for stage, ranked in ranked_by_stage.items()
        },
        "latency_ms": timings,
        "reranking_included": include_reranking,
    }


def _summarize(
    results: list[dict[str, Any]], include_reranking: bool
) -> dict[str, Any]:
    summary: dict[str, Any] = {
        "evaluated_queries": len(results),
        "metrics": {},
        "latency_ms": {},
    }
    stages = BASE_STAGES + ((RERANKED_STAGE,) if include_reranking else ())
    for stage in stages:
        metric_names = results[0]["metrics"][stage] if results else {}
        summary["metrics"][stage] = {
            metric: statistics.fmean(
                result["metrics"][stage][metric] for result in results
            )
            if results
            else 0.0
            for metric in metric_names
        }

    latency_names = results[0]["latency_ms"] if results else {}
    for name in latency_names:
        values = [result["latency_ms"][name] for result in results]
        summary["latency_ms"][name] = {
            "mean": statistics.fmean(values),
            "p50": float(np.percentile(values, 50)),
            "p95": float(np.percentile(values, 95)),
        }

    by_document: dict[str, list[dict[str, Any]]] = {}
    for result in results:
        by_document.setdefault(result["document_title"], []).append(result)
    summary["by_document"] = {
        title: {
            "queries": len(document_results),
            "fused_recall_at_5": statistics.fmean(
                result["metrics"]["fused"]["recall_at_5"]
                for result in document_results
            ),
            "fused_mrr_at_5": statistics.fmean(
                result["metrics"]["fused"]["mrr_at_5"]
                for result in document_results
            ),
            "fused_hit_at_5": statistics.fmean(
                result["metrics"]["fused"]["hit_at_5"]
                for result in document_results
            ),
            **(
                {
                    "reranked_recall_at_5": statistics.fmean(
                        result["metrics"][RERANKED_STAGE]["recall_at_5"]
                        for result in document_results
                    ),
                    "reranked_mrr_at_5": statistics.fmean(
                        result["metrics"][RERANKED_STAGE]["mrr_at_5"]
                        for result in document_results
                    ),
                    "reranked_hit_at_5": statistics.fmean(
                        result["metrics"][RERANKED_STAGE]["hit_at_5"]
                        for result in document_results
                    ),
                }
                if include_reranking
                else {}
            ),
        }
        for title, document_results in sorted(by_document.items())
    }
    return summary


def _write_results(
    output_path: Path,
    dataset_hash: str,
    results: list[dict[str, Any]],
    expected_count: int,
    include_reranking: bool,
) -> None:
    payload = {
        "benchmark_type": "exact_line_identifier_retrieval",
        "dataset_sha256": dataset_hash,
        "expected_query_count": expected_count,
        "reranking_included": include_reranking,
        "results": results,
        "summary": _summarize(results, include_reranking),
        "complete": len(results) == expected_count,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def run_evaluation(
    dataset_path: Path,
    output_path: Path,
    limit: int | None = None,
    resume: bool = True,
    include_reranking: bool = False,
) -> dict[str, Any]:
    dataset_bytes = dataset_path.read_bytes()
    dataset_hash = hashlib.sha256(dataset_bytes).hexdigest()
    dataset = json.loads(dataset_bytes)
    questions = dataset["questions"]
    if limit is not None:
        if limit <= 0:
            raise ValueError("limit must be greater than zero")
        questions = questions[:limit]
    expected_count = len(questions)
    if expected_count == 0:
        raise ValueError("The evaluation dataset contains no questions")

    results: list[dict[str, Any]] = []
    if resume and output_path.exists():
        existing = json.loads(output_path.read_text(encoding="utf-8"))
        if existing.get("dataset_sha256") != dataset_hash:
            raise ValueError(
                "Existing results were created from a different dataset; "
                "choose another output path or disable resume"
            )
        if existing.get("expected_query_count") != expected_count:
            raise ValueError(
                "Existing results use a different query limit; "
                "choose another output path or disable resume"
            )
        if existing.get("reranking_included") != include_reranking:
            raise ValueError(
                "Existing results use a different reranking setting; "
                "choose another output path or disable resume"
            )
        results = existing.get("results", [])

    completed_ids = {result["id"] for result in results}
    if not completed_ids.issubset({question["id"] for question in questions}):
        raise ValueError("Existing result IDs do not match the selected dataset")

    with Session(engine) as session:
        load_indexes(session)
        for question in questions:
            if question["id"] in completed_ids:
                continue
            result = _evaluate_question(session, question, include_reranking)
            results.append(result)
            completed_ids.add(question["id"])
            print(
                f"[{len(completed_ids)}/{expected_count}] {question['id']} "
                f"line_id={question['line_id']} "
                f"fused_hit@5={result['metrics']['fused']['hit_at_5']:.0f} "
                f"latency={result['latency_ms']['total_ms']:.0f}ms",
                flush=True,
            )
            if len(results) % 5 == 0:
                results.sort(key=lambda item: item["id"])
                _write_results(
                    output_path,
                    dataset_hash,
                    results,
                    expected_count,
                    include_reranking,
                )

    results.sort(key=lambda item: item["id"])
    _write_results(
        output_path,
        dataset_hash,
        results,
        expected_count,
        include_reranking,
    )
    return json.loads(output_path.read_text(encoding="utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--limit", type=int)
    parser.add_argument(
        "--resume",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Continue matching partial results when available (default: enabled)",
    )
    parser.add_argument(
        "--include-reranking",
        action="store_true",
        help=(
            "Also evaluate the cross-encoder reranker. This is slow on CPU; "
            "the default benchmark measures dense, sparse, and fused retrieval."
        ),
    )
    args = parser.parse_args()
    result = run_evaluation(
        args.dataset,
        args.output,
        args.limit,
        args.resume,
        args.include_reranking,
    )
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    print(f"Complete: {result['complete']}; results: {args.output}")


if __name__ == "__main__":
    main()

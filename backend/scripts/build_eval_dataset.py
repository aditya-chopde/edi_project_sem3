"""Build a deterministic, retrieval-only benchmark from source line identifiers."""

import argparse
import json
import random
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any

from app import config

LINE_ID_PATTERN = re.compile(r"^\d{8}[A-Za-z]$")
DEFAULT_OUTPUT = config.DATASET_DIR / "evaluation" / "eval_dataset_identifier_en.json"
DEFAULT_SAMPLE_COUNT = 45
DEFAULT_SEED = 42


def _read_candidates(connection: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = connection.execute(
        """
        SELECT c.id, c.document_id, d.title, c.line_id, c.line_ids
        FROM chunk AS c
        JOIN document AS d ON d.id = c.document_id
        WHERE d.status = 'indexed'
        ORDER BY c.id
        """
    )
    chunks_by_line_id: dict[str, set[int]] = defaultdict(set)
    candidates: dict[str, dict[str, Any]] = {}

    for chunk_id, document_id, title, primary_line_id, line_ids_json in rows:
        line_ids = json.loads(line_ids_json or "[]")
        if not isinstance(line_ids, list) or not all(
            isinstance(line_id, str) for line_id in line_ids
        ):
            raise ValueError(f"Chunk {chunk_id} has invalid line_ids metadata")

        for line_id in line_ids:
            if LINE_ID_PATTERN.fullmatch(line_id):
                chunks_by_line_id[line_id.casefold()].add(int(chunk_id))

        if isinstance(primary_line_id, str) and LINE_ID_PATTERN.fullmatch(
            primary_line_id
        ):
            key = primary_line_id.casefold()
            candidates.setdefault(
                key,
                {
                    "line_id": primary_line_id,
                    "document_id": document_id,
                    "title": title,
                },
            )

    for key, candidate in candidates.items():
        candidate["relevant_chunk_ids"] = sorted(chunks_by_line_id.get(key, set()))

    return [
        candidate
        for candidate in candidates.values()
        if candidate["relevant_chunk_ids"]
    ]


def _sample_candidates(
    candidates: list[dict[str, Any]], count: int, seed: int
) -> list[dict[str, Any]]:
    by_document: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        by_document[candidate["document_id"]].append(candidate)

    rng = random.Random(seed)
    document_ids = sorted(by_document)
    for group in by_document.values():
        group.sort(key=lambda candidate: candidate["line_id"].casefold())
        rng.shuffle(group)
    rng.shuffle(document_ids)

    selected = []
    while len(selected) < count:
        added = False
        for document_id in document_ids:
            if by_document[document_id]:
                selected.append(by_document[document_id].pop())
                added = True
                if len(selected) == count:
                    break
        if not added:
            break
    return selected


def build_dataset(
    database_path: Path, sample_count: int = DEFAULT_SAMPLE_COUNT, seed: int = DEFAULT_SEED
) -> dict[str, Any]:
    if sample_count <= 0:
        raise ValueError("sample_count must be greater than zero")
    if not database_path.is_file():
        raise FileNotFoundError(f"Database does not exist: {database_path}")

    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
    try:
        candidates = _read_candidates(connection)
    finally:
        connection.close()

    if sample_count > len(candidates):
        raise ValueError(
            f"Requested {sample_count} samples, but only {len(candidates)} "
            "indexed line identifiers are available"
        )

    selected = _sample_candidates(candidates, sample_count, seed)
    questions = [
        {
            "id": f"identifier-{index:03d}",
            "category": "English",
            "question": (
                "Find the corpus passage identified by the exact source line ID "
                f"{candidate['line_id']}."
            ),
            "line_id": candidate["line_id"],
            "document_id": candidate["document_id"],
            "document_title": candidate["title"],
            "relevant_chunk_ids": candidate["relevant_chunk_ids"],
        }
        for index, candidate in enumerate(selected, start=1)
    ]

    return {
        "benchmark_type": "exact_line_identifier_retrieval",
        "query_language": "English",
        "sample_seed": seed,
        "sample_count": len(questions),
        "indexed_identifier_count": len(candidates),
        "identifier_document_count": len(
            {candidate["document_id"] for candidate in candidates}
        ),
        "questions": questions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=DEFAULT_SAMPLE_COUNT)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--database", type=Path, default=config.DB_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    dataset = build_dataset(args.database, args.count, args.seed)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(dataset, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Created {dataset['sample_count']} English identifier queries "
        f"from {dataset['indexed_identifier_count']} indexed identifiers: "
        f"{args.output}"
    )


if __name__ == "__main__":
    main()

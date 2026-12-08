"""Verify that each evaluation query has a matching indexed source chunk."""

import argparse
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from app import config

LINE_ID_PATTERN = re.compile(r"^\d{8}[A-Za-z]$")
DEFAULT_OUTPUT = config.DATASET_DIR / "evaluation" / "eval_dataset_identifier_en.json"


def verify_dataset(dataset_path: Path, database_path: Path) -> int:
    dataset: dict[str, Any] = json.loads(dataset_path.read_text(encoding="utf-8"))
    questions = dataset.get("questions")
    if dataset.get("benchmark_type") != "exact_line_identifier_retrieval":
        raise ValueError("Unexpected benchmark_type")
    if dataset.get("query_language") != "English":
        raise ValueError("Dataset must contain English queries")
    if not isinstance(questions, list) or not questions:
        raise ValueError("Dataset contains no questions")
    if dataset.get("sample_count") != len(questions):
        raise ValueError("sample_count does not match the question count")
    if len({item.get("id") for item in questions}) != len(questions):
        raise ValueError("Question IDs must be unique")
    if len({item.get("line_id", "").casefold() for item in questions}) != len(
        questions
    ):
        raise ValueError("Source line IDs must be unique")

    connection = sqlite3.connect(f"file:{database_path}?mode=ro", uri=True)
    try:
        for item in questions:
            line_id = item.get("line_id")
            relevant_ids = item.get("relevant_chunk_ids")
            if not isinstance(line_id, str) or not LINE_ID_PATTERN.fullmatch(line_id):
                raise ValueError(f"{item.get('id')} has an invalid line ID")
            if (
                item.get("category") != "English"
                or line_id not in item.get("question", "")
            ):
                raise ValueError(f"{item.get('id')} is not a valid English ID query")
            if not isinstance(relevant_ids, list) or not relevant_ids:
                raise ValueError(f"{item.get('id')} has no relevant chunks")
            if len(set(relevant_ids)) != len(relevant_ids):
                raise ValueError(f"{item.get('id')} has duplicate relevant chunk IDs")

            for chunk_id in relevant_ids:
                row = connection.execute(
                    """
                    SELECT c.line_ids, c.document_id, d.status
                    FROM chunk AS c
                    JOIN document AS d ON d.id = c.document_id
                    WHERE c.id = ?
                    """,
                    (chunk_id,),
                ).fetchone()
                if row is None:
                    raise ValueError(f"Relevant chunk {chunk_id} does not exist")
                line_ids = json.loads(row[0] or "[]")
                if line_id.casefold() not in {
                    value.casefold() for value in line_ids
                }:
                    raise ValueError(
                        f"Chunk {chunk_id} does not contain line ID {line_id}"
                    )
                if row[2] != "indexed":
                    raise ValueError(f"Chunk {chunk_id} is not from an indexed document")

            source = connection.execute(
                """
                SELECT title FROM document
                WHERE id = ? AND status = 'indexed'
                """,
                (item.get("document_id"),),
            ).fetchone()
            if source is None or source[0] != item.get("document_title"):
                raise ValueError(
                    f"{item.get('id')} has an inconsistent source document"
                )
    finally:
        connection.close()

    return len(questions)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--database", type=Path, default=config.DB_PATH)
    args = parser.parse_args()
    count = verify_dataset(args.dataset, args.database)
    print(f"Verified {count} English identifier-retrieval queries.")


if __name__ == "__main__":
    main()

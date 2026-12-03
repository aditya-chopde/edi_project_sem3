"""Run the local API query suite and persist results after each request."""

from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
SUITE_PATH = BACKEND_DIR / "query_test_suite.json"


def citation_titles(response: dict) -> list[str]:
    titles = []
    for citation in response.get("citations", []):
        if isinstance(citation, dict):
            title = citation.get("title") or citation.get("document_title") or ""
        else:
            title = str(citation)
        if title:
            titles.append(str(title))
    return titles


def run_one(api: str, query: dict, timeout: int) -> dict:
    body = json.dumps(
        {"question": query["question"], "answer_language": query["answer_language"]}
    ).encode("utf-8")
    request = urllib.request.Request(
        api,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.monotonic()
    result = {
        "id": query["id"],
        "expected_title_contains": query.get("expected_title_contains", []),
    }
    try:
        with urllib.request.urlopen(request, timeout=timeout) as http_response:
            payload = json.loads(http_response.read().decode("utf-8"))
            titles = citation_titles(payload)
            expected = [x.casefold() for x in result["expected_title_contains"]]
            matched = any(
                fragment in title.casefold()
                for fragment in expected
                for title in titles
            )
            result.update(
                http_status=http_response.status,
                citation_titles=titles,
                expected_source_found=matched,
                outcome=(
                    "PASS" if matched else "WRONG_SOURCE" if titles else "NO_CITATIONS"
                ),
                answer_excerpt=str(payload.get("answer", ""))[:500],
            )
    except urllib.error.HTTPError as error:
        result.update(
            http_status=error.code,
            outcome="HTTP_ERROR",
            error=error.read().decode("utf-8", errors="replace")[:500],
        )
    except Exception as error:  # Keep a failed connection recorded and continue.
        result.update(
            outcome="HTTP_ERROR",
            error=f"{type(error).__name__}: {error}"[:500],
        )
    result["seconds"] = round(time.monotonic() - started, 2)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ids", nargs="*", help="Optional query IDs to run; default is the full suite."
    )
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    suite = json.loads(SUITE_PATH.read_text(encoding="utf-8"))
    selected = [
        query for query in suite["queries"] if not args.ids or query["id"] in args.ids
    ]
    missing = set(args.ids or []) - {query["id"] for query in selected}
    if missing:
        parser.error("unknown query IDs: " + ", ".join(sorted(missing)))

    suite["rerun_results"] = []
    suite["rerun_started"] = date.today().isoformat()
    for number, query in enumerate(selected, 1):
        result = run_one(suite["api"], query, args.timeout)
        suite["rerun_results"].append(result)
        suite["rerun_completed"] = number
        SUITE_PATH.write_text(
            json.dumps(suite, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        print(
            f"[{number}/{len(selected)}] {result['id']}: "
            f"{result['outcome']} ({result.get('http_status', 'no response')}, "
            f"{result['seconds']}s, {len(result.get('citation_titles', []))} citations)",
            flush=True,
        )

    suite["rerun_complete"] = True
    SUITE_PATH.write_text(
        json.dumps(suite, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()

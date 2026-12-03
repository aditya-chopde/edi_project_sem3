"""Upload an HTML folder through the API, pacing requests to the ingest queue."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from upload_ramayana_html import HTML_EXTENSIONS, upload_file


def list_documents(base_url: str, timeout: int) -> list[dict]:
    with urlopen(f"{base_url.rstrip('/')}/api/documents", timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if isinstance(payload, dict):
        payload = payload.get("documents", payload.get("items", []))
    if not isinstance(payload, list):
        raise ValueError("The documents endpoint did not return a document list")
    return payload


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recursively upload .htm/.html files, waiting for ingest queue capacity."
    )
    parser.add_argument("source", type=Path, help="Source folder containing HTML files")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--timeout", type=int, default=300, help="Per-request timeout seconds")
    parser.add_argument(
        "--max-active", type=int, default=24,
        help="Maximum non-indexed API documents before waiting (default: 24)",
    )
    parser.add_argument(
        "--poll-seconds", type=float, default=10,
        help="Seconds between queue checks (default: 10)",
    )
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    if not source.is_dir():
        print(f"Source folder does not exist: {source}", file=sys.stderr)
        return 2
    if args.max_active < 1:
        parser.error("--max-active must be at least 1")

    files = sorted(
        path for path in source.rglob("*")
        if path.is_file() and path.suffix.lower() in HTML_EXTENSIONS
    )
    if not files:
        print(f"No .htm or .html files found in: {source}", file=sys.stderr)
        return 2

    print(f"Uploading {len(files)} HTML file(s) recursively from: {source}", flush=True)
    failures = 0
    for number, path in enumerate(files, 1):
        while True:
            try:
                documents = list_documents(args.url, args.timeout)
            except Exception as error:
                print(
                    f"Could not check API queue: {error}; retrying in {args.poll_seconds:g}s.",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(args.poll_seconds)
                continue

            active = sum(1 for item in documents if item.get("status") not in {"indexed", "failed"})
            if active < args.max_active:
                break
            print(
                f"{number}/{len(files)}: {active} documents active; waiting for queue space.",
                flush=True,
            )
            time.sleep(args.poll_seconds)

        try:
            result = upload_file(path, args.url, args.timeout)
            print(
                f"[{number}/{len(files)}] {path.name}: "
                f"{result.get('status', 'accepted')} (id {result.get('id', 'unknown')})",
                flush=True,
            )
        except Exception as error:
            print(f"[{number}/{len(files)}] {path.name}: {error}", file=sys.stderr, flush=True)
            failures += 1

    print(f"Finished: {len(files) - failures} accepted, {failures} request failures.", flush=True)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

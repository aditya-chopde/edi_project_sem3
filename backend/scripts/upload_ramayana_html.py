"""Upload only Ramayana HTML files; the API extracts their text."""

from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_SOURCE = (
    Path(__file__).resolve().parents[2]
    / "dataset"
    / "1_sanskr"
    / "1_sanskr"
    / "2_epic"
    / "ramayana"
)
HTML_EXTENSIONS = {".htm", ".html"}


def upload_file(path: Path, base_url: str, timeout: int) -> dict:
    boundary = f"----ItihasaUpload{uuid.uuid4().hex}"
    content_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    body = b"".join(
        [
            f"--{boundary}\r\n".encode(),
            f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'.encode(),
            f"Content-Type: {content_type}\r\n\r\n".encode(),
            path.read_bytes(),
            f"\r\n--{boundary}--\r\n".encode(),
        ]
    )
    request = Request(
        f"{base_url.rstrip('/')}/api/documents/upload",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Upload only .htm/.html Ramayana files; extraction happens in the API."
    )
    parser.add_argument(
        "source", nargs="?", type=Path, default=DEFAULT_SOURCE,
        help=f"Ramayana HTML folder (default: {DEFAULT_SOURCE})",
    )
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="API base URL")
    parser.add_argument("--recursive", action="store_true", help="also scan subfolders")
    parser.add_argument("--timeout", type=int, default=300, help="per-file timeout in seconds")
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    if not source.is_dir():
        print(f"Source folder does not exist: {source}", file=sys.stderr)
        return 2

    candidates = source.rglob("*") if args.recursive else source.iterdir()
    files = sorted(
        path for path in candidates
        if path.is_file() and path.suffix.lower() in HTML_EXTENSIONS
    )
    if not files:
        print(f"No .htm or .html files found in: {source}", file=sys.stderr)
        return 2

    print(f"Uploading {len(files)} HTML file(s) from: {source}")
    failed = 0
    for index, path in enumerate(files, start=1):
        try:
            result = upload_file(path, args.url, args.timeout)
            print(
                f"[{index}/{len(files)}] {path.name}: "
                f"{result.get('status', 'accepted')} (id {result.get('id', 'unknown')})"
            )
        except HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            print(f"[{index}/{len(files)}] {path.name}: HTTP {error.code}: {detail}", file=sys.stderr)
            failed += 1
        except (URLError, TimeoutError, OSError, ValueError) as error:
            print(f"[{index}/{len(files)}] {path.name}: {error}", file=sys.stderr)
            failed += 1

    print(f"Finished: {len(files) - failed} accepted, {failed} failed.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

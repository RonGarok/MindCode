"""Build a larger French-only pretraining corpus from Wikimedia via the HF Dataset Viewer API.

This deliberately avoids the Hugging Face \`datasets\` streaming iterator: the
previous implementation left background HTTP/fsspec work alive during Python
shutdown on GitHub Actions.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

DATASET = "wikimedia/wikipedia"
CONFIG = "20231101.fr"
API_BASE = "https://datasets-server.huggingface.co"
MIN_REQUEST_INTERVAL = 1.25
_LAST_REQUEST_AT = 0.0


def wait_for_request_slot() -> None:
    global _LAST_REQUEST_AT
    now = time.monotonic()
    remaining = MIN_REQUEST_INTERVAL - (now - _LAST_REQUEST_AT)
    if remaining > 0:
        time.sleep(remaining)
    _LAST_REQUEST_AT = time.monotonic()


def retry_delay(exc: HTTPError, attempt: int) -> float:
    header = exc.headers.get("Retry-After", "").strip()
    if header:
        try:
            return max(1.0, min(float(header), 180.0))
        except ValueError:
            try:
                retry_at = parsedate_to_datetime(header)
                if retry_at.tzinfo is None:
                    retry_at = retry_at.replace(tzinfo=timezone.utc)
                return max(1.0, min((retry_at - datetime.now(timezone.utc)).total_seconds(), 180.0))
            except (TypeError, ValueError, OverflowError):
                pass
    if exc.code == 429:
        return min(30.0 * (2 ** attempt), 180.0)
    return min(2.0 ** attempt, 30.0)


def clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"\[\d+\]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def split_for(key: str) -> str:
    value = int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % 100
    return "test" if value == 0 else ("validation" if value <= 2 else "train")


def get_json(endpoint: str, params: dict[str, str | int]) -> dict:
    url = f"{API_BASE}/{endpoint}?{urlencode(params)}"
    last_error: Exception | None = None
    attempts = 8
    for attempt in range(attempts):
        wait_for_request_slot()
        request = Request(
            url,
            headers={
                "Accept": "application/json",
                "User-Agent": "Seria-French-Corpus-Builder/1.1",
            },
        )
        try:
            with urlopen(request, timeout=90) as response:
                payload = response.read()
            result = json.loads(payload.decode("utf-8"))
            if not isinstance(result, dict):
                raise RuntimeError(f"Unexpected JSON response from {endpoint}")
            if "error" in result:
                raise RuntimeError(f"Hugging Face {endpoint} API: {result['error']}")
            return result
        except HTTPError as exc:
            last_error = exc
            if exc.code not in (429, 500, 502, 503, 504):
                detail = exc.read().decode("utf-8", errors="replace")[:500]
                raise RuntimeError(
                    f"Hugging Face {endpoint} API returned HTTP {exc.code}: {detail}"
                ) from exc
            delay = retry_delay(exc, attempt)
        except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            last_error = exc
            delay = min(2 ** attempt, 30.0)

        if attempt + 1 < attempts:
            print(
                f"Temporary Dataset Viewer API error ({last_error}); "
                f"waiting {delay:.0f}s before retry {attempt + 2}/{attempts}.",
                flush=True,
            )
            time.sleep(delay)

    raise RuntimeError(
        f"Dataset Viewer API failed after {attempts} attempts: {last_error}"
    ) from last_error

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/fr/wikipedia")
    parser.add_argument("--max-articles", type=int, default=3000)
    parser.add_argument("--min-chars", type=int, default=500)
    parser.add_argument("--max-chars", type=int, default=12000)
    args = parser.parse_args()
    if args.max_articles < 100:
        raise ValueError("--max-articles must be at least 100")

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    handles = {
        name: (out / f"pretraining-{name}.txt").open("w", encoding="utf-8")
        for name in ("train", "validation", "test")
    }
    counts = {name: 0 for name in handles}
    chars = {name: 0 for name in handles}
    seen: set[str] = set()

    try:
        split_info = get_json("splits", {"dataset": DATASET})
        available = split_info.get("splits", [])
        matching = [
            item for item in available
            if item.get("config") == CONFIG and item.get("split") == "train"
        ]
        if not matching:
            configs = sorted({
                f"{item.get('config')}/{item.get('split')}"
                for item in available
            })
            raise RuntimeError(
                f"Dataset configuration {CONFIG}/train not available from Dataset Viewer. "
                f"Available entries: {configs[:30]}"
            )

        offset = 0
        total_rows: int | None = None
        scanned = 0
        max_rows_to_scan = max(args.max_articles * 10, 30000)

        while sum(counts.values()) < args.max_articles and scanned < max_rows_to_scan:
            page = get_json(
                "rows",
                {
                    "dataset": DATASET,
                    "config": CONFIG,
                    "split": "train",
                    "offset": offset,
                    "length": 100,
                },
            )
            if page.get("partial") is True:
                raise RuntimeError(
                    "Hugging Face Dataset Viewer marked this split as partial; "
                    "refusing to silently train on an incomplete slice."
                )
            if total_rows is None:
                total_rows = int(page.get("num_rows_total", 0))
                print(f"Dataset Viewer reports {total_rows:,} rows.", flush=True)

            rows = page.get("rows", [])
            if not rows:
                break

            for item in rows:
                row = item.get("row", {})
                title = str(row.get("title") or "").strip()
                body = clean(str(row.get("text") or ""))
                scanned += 1
                if not title or len(body) < args.min_chars:
                    continue

                key = title.casefold()
                if key in seen:
                    continue
                seen.add(key)
                body = body[:args.max_chars]
                split = split_for(key)
                handles[split].write(f"{title}.\n\n{body}\n\n")
                counts[split] += 1
                chars[split] += len(body)
                if sum(counts.values()) >= args.max_articles:
                    break

            offset += len(rows)
            print(
                f"Scanned {scanned:,} rows; accepted {sum(counts.values()):,}/"
                f"{args.max_articles} articles.",
                flush=True,
            )
            if total_rows is not None and offset >= total_rows:
                break
    finally:
        for handle in handles.values():
            handle.flush()
            handle.close()

    if counts["train"] < 100 or counts["validation"] < 2 or counts["test"] < 2:
        raise RuntimeError(
            f"Dataset Viewer produced too few usable articles: {counts} "
            f"(scanned {scanned:,} rows)"
        )

    manifest = {
        "dataset": DATASET,
        "configuration": CONFIG,
        "license": "CC BY-SA 4.0",
        "source": "https://huggingface.co/datasets/wikimedia/wikipedia",
        "retrieval": "Hugging Face Dataset Viewer REST API (/splits and paginated /rows)",
        "max_articles": args.max_articles,
        "rows_scanned": scanned,
        "articles": counts,
        "characters": chars,
        "split": "Stable SHA-256 title split: 97% train, 2% validation, 1% test.",
        "note": "Text corpus only; downloaded and used only in GitHub Actions, never on the VPS.",
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

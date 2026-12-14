"""Build a larger French-only pretraining corpus from Wikimedia Wikipedia.

The dataset is text, not a pretrained model. This script runs in GitHub Actions;
it is not part of the VPS runtime. Articles are split by a stable hash so the
same article cannot leak across train, validation and test.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path


def clean(text: str) -> str:
    text = text.replace("\\x00", " ")
    text = re.sub(r"\\[\\d+\\]", " ", text)
    text = re.sub(r"\\s+", " ", text)
    return text.strip()


def split_for(key: str) -> str:
    value = int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % 100
    if value == 0:
        return "test"
    if value <= 2:
        return "validation"
    return "train"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="data/fr/wikipedia")
    parser.add_argument("--max-articles", type=int, default=3000)
    parser.add_argument("--min-chars", type=int, default=500)
    parser.add_argument("--max-chars", type=int, default=12000)
    args = parser.parse_args()
    if args.max_articles < 100:
        raise ValueError("--max-articles must be at least 100")

    try:
        from datasets import load_dataset
    except ImportError as exc:
        raise RuntimeError("Install the 'datasets' package in the GitHub Actions runner") from exc

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    handles = {
        name: (out / f"pretraining-{name}.txt").open("w", encoding="utf-8")
        for name in ("train", "validation", "test")
    }
    counts = {name: 0 for name in handles}
    chars = {name: 0 for name in handles}
    seen = set()
    try:
        stream = load_dataset(
            "wikimedia/wikipedia",
            "20231101.fr",
            split="train",
            streaming=True,
        )
        for row in stream:
            title = str(row.get("title", "")).strip()
            body = clean(str(row.get("text", "")))
            if not title or len(body) < args.min_chars:
                continue
            key = title.casefold()
            if key in seen:
                continue
            seen.add(key)
            body = body[:args.max_chars]
            split = split_for(key)
            handles[split].write(f"{title}.\\n\\n{body}\\n\\n")
            counts[split] += 1
            chars[split] += len(body)
            if sum(counts.values()) >= args.max_articles:
                break
    finally:
        for handle in handles.values():
            handle.close()

    if counts["train"] < 100 or counts["validation"] < 2 or counts["test"] < 2:
        raise RuntimeError(f"Dataset stream produced too few usable articles: {counts}")

    manifest = {
        "dataset": "wikimedia/wikipedia",
        "configuration": "20231101.fr",
        "license": "CC BY-SA 4.0 (Wikimedia article content; retain attribution and share-alike terms)",
        "source": "https://huggingface.co/datasets/wikimedia/wikipedia",
        "max_articles": args.max_articles,
        "articles": counts,
        "characters": chars,
        "split": "stable SHA-256 hash of normalized article title: 97% train, 2% validation, 1% test",
        "note": "This is a text corpus, not a pretrained model. It is downloaded and consumed only by the GitHub Actions training job."
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )
    print(json.dumps(manifest, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()

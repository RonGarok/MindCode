"""Build a larger French-only pretraining corpus from Wikimedia Wikipedia."""
from __future__ import annotations
import argparse, gc, hashlib, json, re
from pathlib import Path

def clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"\[\d+\]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()

def split_for(key: str) -> str:
    value = int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) % 100
    return "test" if value == 0 else ("validation" if value <= 2 else "train")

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
        raise RuntimeError("Install datasets in the GitHub Actions runner") from exc

    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    handles = {name: (out / f"pretraining-{name}.txt").open("w", encoding="utf-8")
               for name in ("train", "validation", "test")}
    counts = {name: 0 for name in handles}
    chars = {name: 0 for name in handles}
    seen = set()
    stream = None
    iterator = None
    try:
        stream = load_dataset("wikimedia/wikipedia", "20231101.fr",
                              split="train", streaming=True)
        iterator = iter(stream)
        for row in iterator:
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
            handles[split].write(f"{title}.\n\n{body}\n\n")
            counts[split] += 1
            chars[split] += len(body)
            if sum(counts.values()) >= args.max_articles:
                break
    finally:
        close = getattr(iterator, "close", None)
        if callable(close):
            close()
        for handle in handles.values():
            handle.flush()
            handle.close()
        del iterator
        del stream
        gc.collect()

    if counts["train"] < 100 or counts["validation"] < 2 or counts["test"] < 2:
        raise RuntimeError(f"Dataset stream produced too few usable articles: {counts}")
    manifest = {
        "dataset": "wikimedia/wikipedia",
        "configuration": "20231101.fr",
        "license": "CC BY-SA 4.0",
        "source": "https://huggingface.co/datasets/wikimedia/wikipedia",
        "max_articles": args.max_articles,
        "articles": counts,
        "characters": chars,
        "split": "Stable SHA-256 title split: 97% train, 2% validation, 1% test.",
        "note": "Text corpus only; downloaded and used only in GitHub Actions, never on the VPS."
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False), flush=True)

if __name__ == "__main__":
    main()

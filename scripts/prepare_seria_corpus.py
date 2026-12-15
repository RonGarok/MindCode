#!/usr/bin/env python3
"""Rebuild the Seria v0.3 French corpus deterministically from Wikimedia."""
from datasets import load_dataset
from pathlib import Path
import hashlib
import json
import re

BASE = Path("data/fr/seria-v0.3")
RAW = BASE / "raw"
BASE.mkdir(parents=True, exist_ok=True)
RAW.mkdir(parents=True, exist_ok=True)

MAX_DOCUMENTS = 100_000
SPLITS = {
    "train": (0, 95),
    "validation": (95, 98),
    "test": (98, 100),
}
MISSING_DATE = re.compile(r"\b(?:né|née|mort|morte)\s+le\s+à\b", re.IGNORECASE)

raw_files = {
    name: (RAW / f"pretraining-{name}.txt").open("w", encoding="utf-8")
    for name in SPLITS
}
clean_files = {
    name: (BASE / f"pretraining-{name}.txt").open("w", encoding="utf-8")
    for name in SPLITS
}
counts = {name: {"raw": 0, "clean": 0, "removed": 0, "words": 0} for name in SPLITS}
seen = set()

try:
    dataset = load_dataset(
        "wikimedia/wikipedia", "20231101.fr", split="train", streaming=True
    )
    for index, item in enumerate(dataset):
        if index >= MAX_DOCUMENTS:
            break
        text = " ".join(str(item.get("text", "")).split())
        if len(text) < 300:
            continue
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        bucket = int(digest[:8], 16) % 100
        split = next(name for name, (lo, hi) in SPLITS.items() if lo <= bucket < hi)
        raw_files[split].write(text + "\n")
        counts[split]["raw"] += 1
        if MISSING_DATE.search(text):
            counts[split]["removed"] += 1
            continue
        clean_files[split].write(text + "\n")
        counts[split]["clean"] += 1
        counts[split]["words"] += len(text.split())
finally:
    for stream in [*raw_files.values(), *clean_files.values()]:
        stream.close()

manifest = {
    "dataset": "wikimedia/wikipedia",
    "configuration": "20231101.fr",
    "source_license": "CC BY-SA 3.0 / GFDL (verify source attribution and share-alike obligations)",
    "max_source_records": MAX_DOCUMENTS,
    "split_method": "sha256(text) first 8 hex digits modulo 100; 95/3/2",
    "cleaning": "Removed documents matching the missing-date pattern used in the initial Colab audit.",
    "counts": counts,
}
(BASE / "corpus-manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
)
for name, values in counts.items():
    print(f"{name}: raw={values['raw']:,}, kept={values['clean']:,}, "
          f"removed={values['removed']:,}, words={values['words']:,}")
print(f"Manifest: {BASE / 'corpus-manifest.json'}")

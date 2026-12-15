import argparse
import json
from pathlib import Path

from seria.data import normalize_instruction, TextTokenDataset
from seria.tokenizer import load_tokenizer


def count_text(path):
    characters = words = lines = 0
    with Path(path).open("r", encoding="utf-8") as stream:
        for line in stream:
            characters += len(line)
            words += len(line.split())
            lines += 1
    return characters, words, lines


def audit_instructions(path):
    valid = 0
    errors = []
    with Path(path).open("r", encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                normalize_instruction(json.loads(line), line_no)
                valid += 1
            except Exception as exc:
                errors.append(f"{path}:{line_no}: {exc}")
    return valid, errors


def main():
    parser = argparse.ArgumentParser(description="Audit des corpus Seria v0.3.")
    parser.add_argument("--data-dir", default="data/fr/seria-v0.3")
    parser.add_argument("--tokenizer", default="artifacts/tokenizer.json")
    parser.add_argument("--seq-len", type=int, default=2048)
    parser.add_argument("--skip-token-count", action="store_true")
    args = parser.parse_args()

    root = Path(args.data_dir)
    tokenizer = None
    if not args.skip_token_count and Path(args.tokenizer).is_file():
        tokenizer, _ = load_tokenizer(args.tokenizer)

    for split in ("train", "validation", "test"):
        text_path = root / f"pretraining-{split}.txt"
        if text_path.is_file():
            chars, words, lines = count_text(text_path)
            print(
                f"\nPRETRAIN {split}: {chars:,} caractères | "
                f"{words:,} mots | {lines:,} lignes"
            )
            if tokenizer is not None:
                try:
                    dataset = TextTokenDataset(text_path, tokenizer, args.seq_len)
                    print(
                        f"  tokens: {dataset.token_count:,} | "
                        f"séquences de {args.seq_len}: {len(dataset):,}"
                    )
                except Exception as exc:
                    print(f"  ERREUR tokenisation: {exc}")
        else:
            print(f"MANQUANT: {text_path}")

        instruction_path = root / f"instructions-{split}.jsonl"
        if instruction_path.is_file():
            valid, errors = audit_instructions(instruction_path)
            print(f"SFT {split}: {valid:,} exemples valides | {len(errors)} erreurs")
            for error in errors[:5]:
                print("  ERREUR:", error)
        else:
            print(f"MANQUANT: {instruction_path}")


if __name__ == "__main__":
    main()

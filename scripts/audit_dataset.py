import argparse, json
from pathlib import Path
from collections import Counter
from seria.data import normalize_instruction
from seria.tokenizer import load_tokenizer


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--data-dir",default="data/fr/combined")
    ap.add_argument("--tokenizer",default="artifacts/tokenizer.json")
    args=ap.parse_args(); root=Path(args.data_dir)
    for split in ("train","validation","test"):
        path=root/f"pretraining-{split}.txt"
        if path.exists():
            text=path.read_text(encoding="utf-8")
            print(f"\nPRETRAIN {split}: {len(text):,} caractères | {len(text.split()):,} mots | {len(text.splitlines()):,} lignes")
            tok_path=Path(args.tokenizer)
            if tok_path.exists():
                tok,_=load_tokenizer(tok_path); print(f"  tokens BPE: {len(tok.encode(text).ids):,}")
        else: print(f"MANQUANT: {path}")
        ip=root/f"instructions-{split}.jsonl"
        if ip.exists():
            count=0; errors=[]
            for n,line in enumerate(ip.read_text(encoding="utf-8").splitlines(),1):
                if not line.strip(): continue
                try: normalize_instruction(json.loads(line),n); count+=1
                except Exception as e: errors.append(str(e))
            print(f"SFT {split}: {count} exemples valides | {len(errors)} erreurs")
            for e in errors[:5]: print("  ERREUR:",e)
        else: print(f"MANQUANT: {ip}")


if __name__=="__main__": main()

"""Add original Seria corpus notes to the existing shared SQLite memory.

This operation is additive and idempotent: it never clears or rebuilds the DB.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path
from ..knowledge import KnowledgeStore

def seed(db_path: str, seed_path: str) -> tuple[int,int]:
    rows=json.loads(Path(seed_path).read_text(encoding="utf-8"))
    store=KnowledgeStore(db_path)
    inserted=0
    for row in rows:
        uri="seria://corpus/fr/"+row["slug"]
        if store.add_document_if_absent(uri,row["title"],row["text"],0.75):
            inserted+=1
    return inserted,store.count()

def main():
    parser=argparse.ArgumentParser(description="Append original French corpus notes to an existing Seria knowledge DB.")
    parser.add_argument("--db",default="storage/knowledge.sqlite")
    parser.add_argument("--seed",default="data/fr/knowledge-seed.json")
    args=parser.parse_args()
    inserted,total=seed(args.db,args.seed)
    print(json.dumps({"inserted":inserted,"active_documents_total":total,"database":str(Path(args.db).resolve())},ensure_ascii=False))
if __name__=="__main__": main()

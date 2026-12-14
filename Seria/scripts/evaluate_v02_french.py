"""Run a small, fixed French generation check on a Seria v0.2 checkpoint."""
from __future__ import annotations

import argparse
from pathlib import Path

from seria.v02.inference import SeriaV02Runner

PROMPTS = [
    "Explique simplement ce qu'est un système d'exploitation.",
    "Quelle est la différence entre un fait et une hypothèse ?",
    "Corrige cette phrase : Les réponse sont juste.",
    "Présente les étapes d'un dépannage informatique.",
    "Rédige un court message poli pour demander une information.",
    "Pourquoi faut-il vérifier une information avant de l'affirmer ?",
    "Raconte en quelques phrases une personne qui arrive à une gare.",
    "Quelle différence entre le passé composé et l'imparfait ?",
]

CONVERSATION_PROMPTS = [
    (
        "Bonjour, comment vas-tu ?",
        "### SYSTEM\nTu es Seria, un assistant francophone clair et naturel.\n"
        "### USER\nBonjour\n### ASSISTANT\nBonjour ! Comment puis-je t'aider ?\n"
        "### USER\nÇa va, merci. Et toi ?\n### ASSISTANT\n",
    ),
    (
        "Suivi de contexte : expliquer plus simplement",
        "### SYSTEM\nTu es Seria, un assistant francophone clair et naturel.\n"
        "### USER\nExplique-moi le DNS.\n### ASSISTANT\nLe DNS associe un nom de domaine à une adresse IP.\n"
        "### USER\nPlus simplement.\n### ASSISTANT\n",
    ),
    (
        "Suivi de contexte : demande de précision",
        "### SYSTEM\nTu es Seria, un assistant francophone clair et naturel.\n"
        "### USER\nMon programme Python ne fonctionne pas.\n### ASSISTANT\nQuel message d'erreur obtiens-tu ?\n"
        "### USER\nFileNotFoundError.\n### ASSISTANT\n",
    ),
]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--checkpoint", default="checkpoints/seria-v02-fr.pt")
    parser.add_argument("--tokenizer", default="tokenizers/seria-bpe.json")
    parser.add_argument("--max-new-tokens", type=int, default=80)
    args = parser.parse_args()

    runner = SeriaV02Runner.from_checkpoint(args.checkpoint, args.tokenizer, device="cpu")
    for index, question in enumerate(PROMPTS, 1):
        prompt = (
            "### SYSTEM\nTu es Seria, un assistant francophone clair, naturel et précis. "
            "Réponds directement et signale les incertitudes.\n"
            f"### USER\n{question}\n### ASSISTANT\n"
        )
        answer = runner.generate(
            prompt,
            max_new_tokens=args.max_new_tokens,
            temperature=0.25,
            top_k=20,
        ).strip()
        print(f"\n[{index}] {question}\n{answer or '[aucune sortie]'}")

    for index, (label, prompt) in enumerate(CONVERSATION_PROMPTS, 1):
        answer = runner.generate(
            prompt,
            max_new_tokens=args.max_new_tokens,
            temperature=0.25,
            top_k=20,
        ).strip()
        print(f"\n[conversation {index}] {label}\n{answer or '[aucune sortie]'}")


if __name__ == "__main__":
    main()

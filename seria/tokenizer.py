import argparse
from pathlib import Path
from tokenizers import Tokenizer, models, trainers, pre_tokenizers, decoders, processors

SPECIAL_TOKENS = ["[PAD]", "[UNK]", "[BOS]", "[EOS]", "[USER]", "[ASSISTANT]"]


def train_tokenizer(input_path, output_path, vocab_size=16384, min_frequency=2):
    input_path = Path(input_path)
    output_path = Path(output_path)
    if not input_path.is_file():
        raise FileNotFoundError(f"Corpus d'entraînement introuvable: {input_path}")
    output_path.parent.mkdir(parents=True, exist_ok=True)

    tokenizer = Tokenizer(models.BPE(unk_token="[UNK]"))
    tokenizer.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tokenizer.decoder = decoders.ByteLevel()
    trainer = trainers.BpeTrainer(
        vocab_size=vocab_size,
        min_frequency=min_frequency,
        special_tokens=SPECIAL_TOKENS,
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
    )
    tokenizer.train([str(input_path)], trainer)
    tokenizer.post_processor = processors.TemplateProcessing(
        single="$A", pair="$A $B", special_tokens=[]
    )

    actual_size = tokenizer.get_vocab_size()
    if actual_size != vocab_size:
        raise ValueError(
            f"Vocabulaire obtenu: {actual_size}; taille demandée: {vocab_size}. "
            "Vérifie la diversité et le volume du corpus."
        )
    for expected_id, token in enumerate(SPECIAL_TOKENS):
        actual_id = tokenizer.token_to_id(token)
        if actual_id != expected_id:
            raise RuntimeError(
                f"ID inattendu pour {token}: {actual_id}, attendu: {expected_id}"
            )

    tokenizer.save(str(output_path))
    return tokenizer


def load_tokenizer(path):
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(
            f"Tokenizer introuvable: {path}. Lance d'abord la commande tokenizer train."
        )
    tokenizer = Tokenizer.from_file(str(path))
    ids = {name: tokenizer.token_to_id(name) for name in SPECIAL_TOKENS}
    missing = [name for name, token_id in ids.items() if token_id is None]
    if missing:
        raise ValueError(f"Tokens spéciaux manquants: {missing}")
    return tokenizer, ids


def main():
    parser = argparse.ArgumentParser(description="Entraînement et vérification du tokenizer Seria.")
    subparsers = parser.add_subparsers(dest="command", required=True)
    train = subparsers.add_parser("train")
    train.add_argument("--input", required=True)
    train.add_argument("--output", required=True)
    train.add_argument("--vocab-size", type=int, default=16384)
    train.add_argument("--min-frequency", type=int, default=2)
    args = parser.parse_args()

    tokenizer = train_tokenizer(
        args.input, args.output, args.vocab_size, args.min_frequency
    )
    print(f"Tokenizer écrit dans {args.output}")
    print(f"Vocabulaire: {tokenizer.get_vocab_size()} tokens")
    print("Tokens spéciaux:", {name: tokenizer.token_to_id(name) for name in SPECIAL_TOKENS})


if __name__ == "__main__":
    main()

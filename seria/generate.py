import argparse
import hashlib
from pathlib import Path

import torch
import yaml

from .model import SeriaConfig, SeriaModel
from .tokenizer import load_tokenizer


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@torch.no_grad()
def generate(model, tokenizer, prompt, device, mode="chat",
             max_new_tokens=160, temperature=0.8, top_k=40, seed=42):
    if temperature <= 0:
        raise ValueError("temperature doit être strictement positive")
    if max_new_tokens < 1:
        raise ValueError("max_new_tokens doit être >= 1")

    if mode == "chat":
        prompt = f"[USER]\n{prompt.strip()}\n[ASSISTANT]\n"
    prompt_ids = tokenizer.encode(prompt).ids
    if not prompt_ids:
        raise ValueError("Le prompt ne contient aucun token.")

    generator = torch.Generator(device=device)
    generator.manual_seed(seed)
    context = torch.tensor(
        [prompt_ids[-model.config.max_seq_len:]], dtype=torch.long, device=device
    )
    generated_ids = []
    eos_id = tokenizer.token_to_id("[EOS]")

    model.eval()
    for _ in range(max_new_tokens):
        input_context = context[:, -model.config.max_seq_len:]
        logits, _ = model(input_context)
        next_logits = logits[:, -1, :] / temperature

        if top_k > 0:
            k = min(top_k, next_logits.size(-1))
            values, _ = torch.topk(next_logits, k)
            next_logits[next_logits < values[:, [-1]]] = -float("inf")

        probabilities = torch.softmax(next_logits, dim=-1)
        next_token = torch.multinomial(probabilities, num_samples=1, generator=generator)
        token_id = int(next_token.item())
        if token_id == eos_id:
            break
        generated_ids.append(token_id)
        context = torch.cat((context, next_token), dim=1)

    return tokenizer.decode(generated_ids, skip_special_tokens=True)


def main():
    parser = argparse.ArgumentParser(description="Génération autoregressive avec Seria v0.3.")
    parser.add_argument("--config", default="configs/seria-v0.3.yaml")
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--mode", choices=("chat", "completion"), default="chat")
    parser.add_argument("--max-new-tokens", type=int, default=160)
    parser.add_argument("--temperature", type=float, default=0.7)
    parser.add_argument("--top-k", type=int, default=40)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model_cfg = SeriaConfig(**cfg["model"], gradient_checkpointing=False)
    model = SeriaModel(model_cfg).to(device)

    checkpoint_path = args.checkpoint or str(
        Path(cfg["training"]["output_dir"]) / "seria-sft-final.pt"
    )
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    checkpoint_tokenizer_hash = checkpoint.get("tokenizer_sha256")
    model.load_state_dict(checkpoint["model"], strict=True)
    del checkpoint

    tokenizer_path = Path(cfg["tokenizer"]["path"])
    tokenizer, _ = load_tokenizer(tokenizer_path)
    current_hash = sha256_file(tokenizer_path)
    if checkpoint_tokenizer_hash != current_hash:
        raise ValueError(
            "Le tokenizer ne correspond pas au checkpoint. Génération annulée."
        )

    result = generate(
        model, tokenizer, args.prompt, device,
        mode=args.mode,
        max_new_tokens=args.max_new_tokens,
        temperature=args.temperature,
        top_k=args.top_k,
        seed=args.seed,
    )
    print(result)


if __name__ == "__main__":
    main()

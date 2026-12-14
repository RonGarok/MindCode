import argparse
from pathlib import Path
import yaml
import torch
from .model import SeriaConfig, SeriaModel
from .tokenizer import load_tokenizer


@torch.no_grad()
def generate(model, tokenizer, prompt, device, max_new_tokens=160, temperature=0.8, top_k=40):
    if temperature <= 0:
        raise ValueError("temperature doit être strictement positive")
    ids = tokenizer.encode(prompt).ids
    if not ids:
        raise ValueError("Le prompt ne contient aucun token.")
    x = torch.tensor([ids[-model.config.max_seq_len:]], dtype=torch.long, device=device)
    model.eval()
    for _ in range(max_new_tokens):
        context = x[:, -model.config.max_seq_len:]
        logits, _ = model(context)
        next_logits = logits[:, -1, :] / temperature
        if top_k > 0:
            values, _ = torch.topk(next_logits, min(top_k, next_logits.size(-1)))
            next_logits[next_logits < values[:, [-1]]] = -float("inf")
        probs = torch.softmax(next_logits, dim=-1)
        next_id = torch.multinomial(probs, num_samples=1)
        x = torch.cat((x, next_id), dim=1)
        if next_id.item() == tokenizer.token_to_id("[EOS]"):
            break
    return tokenizer.decode(x[0].tolist(), skip_special_tokens=True)


def main():
    parser = argparse.ArgumentParser(description="Génération autoregressive avec Seria.")
    parser.add_argument("--config", default="configs/seria.yaml")
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--prompt", required=True)
    parser.add_argument("--max-new-tokens", type=int, default=160)
    parser.add_argument("--temperature", type=float, default=0.8)
    parser.add_argument("--top-k", type=int, default=40)
    args = parser.parse_args()
    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = SeriaModel(SeriaConfig(**cfg["model"])).to(device)
    checkpoint = args.checkpoint or str(Path(cfg["training"]["output_dir"]) / "seria-sft-final.pt")
    state = torch.load(checkpoint, map_location=device, weights_only=False)
    model.load_state_dict(state["model"])
    tokenizer, _ = load_tokenizer(cfg["tokenizer"]["path"])
    result = generate(model, tokenizer, args.prompt, device, args.max_new_tokens, args.temperature, args.top_k)
    print(result)


if __name__ == "__main__":
    main()

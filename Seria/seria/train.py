"""Minimal from-scratch next-byte training loop."""
import argparse
from pathlib import Path
import torch
from torch.nn import functional as F
from .config import ModelConfig
from .model import SeriaTransformer
from .tokenizer import ByteTokenizer, BOS, EOS

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/train.txt")
    parser.add_argument("--steps", type=int, default=2000)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--seq-len", type=int, default=256)
    parser.add_argument("--lr", type=float, default=3e-4)
    parser.add_argument("--output", default="checkpoints/seria.pt")
    args = parser.parse_args()
    source = Path(args.input)
    if not source.is_absolute():
        source = ROOT / source
    if not source.is_file():
        raise SystemExit(f"Training file not found: {source}")
    text = source.read_text(encoding="utf-8")
    tok = ByteTokenizer()
    data = torch.tensor(tok.encode(text, add_bos=True, add_eos=True), dtype=torch.long)
    if len(data) < args.seq_len + 2:
        raise SystemExit("Training corpus is too small for the selected sequence length.")
    cfg = ModelConfig(max_seq_len=args.seq_len)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    model = SeriaTransformer(cfg).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr)
    model.train()
    for step in range(1, args.steps + 1):
        starts = torch.randint(0, len(data) - args.seq_len - 1, (args.batch_size,))
        x = torch.stack([data[i:i + args.seq_len] for i in starts]).to(device)
        y = torch.stack([data[i + 1:i + args.seq_len + 1] for i in starts]).to(device)
        _, loss = model(x, y)
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        if step % 100 == 0 or step == 1:
            print(f"step={step}/{args.steps} loss={loss.item():.4f}")
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"config": cfg.__dict__, "model": model.state_dict()}, output)
    print(f"Saved checkpoint: {output}")

if __name__ == "__main__":
    main()

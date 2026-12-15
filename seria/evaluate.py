import argparse
import hashlib
import math
from pathlib import Path

import torch
import yaml
from torch.utils.data import DataLoader

from .model import SeriaConfig, SeriaModel
from .tokenizer import load_tokenizer
from .data import TextTokenDataset, InstructionDataset


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@torch.no_grad()
def evaluate(model, loader, device, amp, max_batches=None):
    model.eval()
    losses = []
    for index, (x, y) in enumerate(loader):
        if max_batches is not None and index >= max_batches:
            break
        x = x.to(device)
        y = y.to(device)
        if amp:
            with torch.autocast(device_type="cuda", dtype=torch.float16):
                _, loss = model(x, y)
        else:
            _, loss = model(x, y)
        if loss is not None and torch.isfinite(loss):
            losses.append(float(loss.item()))
    if not losses:
        raise RuntimeError("Aucune loss valide: vérifie le split et le dataset.")
    return sum(losses) / len(losses), len(losses)


def main():
    parser = argparse.ArgumentParser(description="Évaluation de Seria v0.3.")
    parser.add_argument("--config", default="configs/seria-v0.3.yaml")
    parser.add_argument("--task", choices=("pretrain", "sft"), default="pretrain")
    parser.add_argument("--split", choices=("validation", "test"), default="test")
    parser.add_argument("--checkpoint", default=None)
    parser.add_argument("--max-batches", type=int, default=None)
    args = parser.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    amp = device.type == "cuda" and bool(cfg["training"].get("fp16", True))

    model_cfg = SeriaConfig(**cfg["model"], gradient_checkpointing=False)
    model = SeriaModel(model_cfg).to(device)
    default_name = f"seria-{args.task}-final.pt"
    checkpoint_path = args.checkpoint or str(Path(cfg["training"]["output_dir"]) / default_name)
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    checkpoint_tokenizer_hash = checkpoint.get("tokenizer_sha256")
    model.load_state_dict(checkpoint["model"], strict=True)
    del checkpoint

    tokenizer_path = Path(cfg["tokenizer"]["path"])
    tokenizer, special_ids = load_tokenizer(tokenizer_path)
    tokenizer_hash = sha256_file(tokenizer_path)
    if checkpoint_tokenizer_hash != tokenizer_hash:
        raise ValueError(
            "Le tokenizer chargé ne correspond pas au checkpoint. "
            "Évaluation annulée pour éviter une métrique trompeuse."
        )

    data_cfg = cfg["data"]
    root = Path(data_cfg["dir"])
    if args.task == "pretrain":
        dataset_path = root / data_cfg[f"pretrain_{args.split}"]
        dataset = TextTokenDataset(
            dataset_path, tokenizer, model_cfg.max_seq_len,
            cache_dir=data_cfg.get("cache_dir"),
        )
    else:
        dataset_path = root / data_cfg[f"sft_{args.split}"]
        dataset = InstructionDataset(dataset_path, tokenizer, model_cfg.max_seq_len, special_ids)

    loader = DataLoader(
        dataset,
        batch_size=int(cfg["training"].get("batch_size", 1)),
        shuffle=False,
        num_workers=0,
    )
    loss, batch_count = evaluate(model, loader, device, amp, args.max_batches)
    perplexity = math.exp(min(loss, 20.0))
    print(f"Task: {args.task} | split: {args.split}")
    print(f"Checkpoint: {checkpoint_path}")
    print(f"Loss: {loss:.4f} | perplexité: {perplexity:.2f} | batches: {batch_count}")
    print(f"Tokenizer SHA256: {tokenizer_hash}")


if __name__ == "__main__":
    main()

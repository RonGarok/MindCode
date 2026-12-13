"""Instruction-aware training for Seria's byte-level causal Transformer.

Preferred input: JSONL with {"prompt": "...", "completion": "..."} or
{"messages": [{"role": "user", "content": "..."}, {"role": "assistant", "content": "..."}]}.
Plain UTF-8 text remains supported as legacy language-model training, but it does
not teach the model to answer instructions.
"""
import argparse
import json
import math
import random
from pathlib import Path

import torch

from .config import ModelConfig
from .model import SeriaTransformer
from .tokenizer import ByteTokenizer, BOS, EOS

ROOT = Path(__file__).resolve().parents[1]


def configure_cpu(threads: int | None = None) -> None:
    if threads is None:
        threads = int(__import__("os").environ.get("SERIA_CPU_THREADS", "0"))
    if threads > 0:
        torch.set_num_threads(threads)
    try:
        torch.set_num_interop_threads(1)
    except RuntimeError:
        pass


def render_messages(messages: list[dict]) -> tuple[str, str] | None:
    if not messages or not isinstance(messages[-1], dict):
        return None
    last = messages[-1]
    if last.get("role") != "assistant":
        return None
    prompt_parts = []
    for item in messages[:-1]:
        if not isinstance(item, dict):
            continue
        role = str(item.get("role", "user")).upper()
        content = str(item.get("content", ""))
        if role in ("SYSTEM", "USER", "ASSISTANT", "DEVELOPER"):
            prompt_parts.append(f"### {role}\n{content}\n")
    prompt_parts.append("### ASSISTANT\n")
    return "".join(prompt_parts), str(last.get("content", ""))


def load_examples(path: Path, tokenizer: ByteTokenizer) -> tuple[list[tuple[list[int], list[int]]], str]:
    raw = path.read_text(encoding="utf-8")
    examples: list[tuple[list[int], list[int]]] = []
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    jsonl = False
    if lines:
        try:
            parsed = [json.loads(line) for line in lines]
            jsonl = all(isinstance(obj, dict) for obj in parsed)
        except json.JSONDecodeError:
            parsed = []
    if jsonl:
        for obj in parsed:
            pair = None
            if isinstance(obj.get("prompt"), str) and isinstance(obj.get("completion"), str):
                pair = (obj["prompt"], obj["completion"])
            elif isinstance(obj.get("messages"), list):
                pair = render_messages(obj["messages"])
            if pair and pair[1].strip():
                p, c = pair
                prompt_ids = tokenizer.encode(p, add_bos=True)
                completion_ids = tokenizer.encode(c) + [EOS]
                examples.append((prompt_ids, completion_ids))
        mode = "instruction-jsonl"
    else:
        # Legacy fallback: raw text only trains next-byte continuation.
        ids = tokenizer.encode(raw, add_bos=True) + [EOS]
        examples = [([BOS], ids[1:])] if len(ids) > 2 else []
        mode = "legacy-plain-text"
    return examples, mode


def make_batch(examples, batch_size: int, seq_len: int, device: torch.device):
    chosen = random.choices(examples, k=batch_size)
    xs, ys = [], []
    for prompt, completion in chosen:
        tokens = prompt + completion
        prompt_len = len(prompt)
        # Pick a completion target first; every sample then has at least one valid label.
        target_pos = random.randint(prompt_len, len(tokens) - 1)
        low = max(0, target_pos - seq_len)
        high = min(target_pos - 1, len(tokens) - 2)
        start = random.randint(low, max(low, high))
        chunk = tokens[start:start + seq_len + 1]
        x = chunk[:-1]
        y = chunk[1:]
        first_target_index = start + 1
        masked = [target if first_target_index + i >= prompt_len else -100
                  for i, target in enumerate(y)]
        if len(x) < seq_len:
            pad = seq_len - len(x)
            x += [EOS] * pad
            masked += [-100] * pad
        xs.append(x[:seq_len])
        ys.append(masked[:seq_len])
    return (torch.tensor(xs, dtype=torch.long, device=device),
            torch.tensor(ys, dtype=torch.long, device=device))


@torch.no_grad()
def evaluate(model, examples, batch_size, seq_len, device, batches=12):
    model.eval()
    losses = []
    for _ in range(batches):
        x, y = make_batch(examples, batch_size, seq_len, device)
        _, loss = model(x, y)
        if loss is not None and torch.isfinite(loss):
            losses.append(float(loss.item()))
    model.train()
    return sum(losses) / len(losses) if losses else float("nan")


def main():
    parser = argparse.ArgumentParser(description="Train Seria on CPU or CUDA.")
    parser.add_argument("--input", default="data/train.jsonl")
    parser.add_argument("--steps", type=int, default=3000)
    parser.add_argument("--batch-size", type=int, default=8)
    parser.add_argument("--seq-len", type=int, default=256)
    parser.add_argument("--lr", type=float, default=2e-4)
    parser.add_argument("--weight-decay", type=float, default=0.1)
    parser.add_argument("--eval-interval", type=int, default=200)
    parser.add_argument("--eval-batches", type=int, default=12)
    parser.add_argument("--cpu-threads", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output", default="checkpoints/seria.pt")
    args = parser.parse_args()
    if args.steps < 1 or args.batch_size < 1 or args.seq_len < 16:
        raise SystemExit("--steps and --batch-size must be positive; --seq-len must be >= 16")
    configure_cpu(args.cpu_threads)
    random.seed(args.seed)
    torch.manual_seed(args.seed)

    source = Path(args.input)
    if not source.is_absolute():
        source = ROOT / source
    if not source.is_file():
        raise SystemExit(f"Training file not found: {source}")
    tokenizer = ByteTokenizer()
    examples, mode = load_examples(source, tokenizer)
    examples = [(p, c) for p, c in examples if c and len(p) + len(c) >= 3]
    if not examples:
        raise SystemExit("No usable examples. For instruction training, use JSONL prompt/completion or messages records.")
    if len(examples) < 2 and mode != "legacy-plain-text":
        raise SystemExit("Need at least two usable JSONL examples for a train/validation split.")
    if mode == "legacy-plain-text":
        print("WARNING: plain text is legacy LM training, not instruction tuning. Use JSONL prompt/completion data for chat behavior.")
    random.shuffle(examples)
    if len(examples) >= 5:
        split = max(1, int(len(examples) * 0.9))
        train_examples, val_examples = examples[:split], examples[split:]
    else:
        train_examples, val_examples = examples, examples
        if mode == "legacy-plain-text":
            print("WARNING: validation reuses the training text; val_loss is not an independent quality estimate.")
    cfg = ModelConfig(max_seq_len=args.seq_len)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = SeriaTransformer(cfg).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr,
                                  weight_decay=args.weight_decay, foreach=(device.type == "cuda"))
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=args.steps)
    print(f"mode={mode} examples={len(examples)} train={len(train_examples)} val={len(val_examples)}")
    print(f"device={device} cpu_threads={torch.get_num_threads()} params={sum(p.numel() for p in model.parameters()):,}")
    best_val = math.inf
    output = Path(args.output)
    if not output.is_absolute():
        output = ROOT / output
    output.parent.mkdir(parents=True, exist_ok=True)

    for step in range(1, args.steps + 1):
        model.train()
        x, y = make_batch(train_examples, args.batch_size, args.seq_len, device)
        optimizer.zero_grad(set_to_none=True)
        _, loss = model(x, y)
        if loss is None or not torch.isfinite(loss):
            raise RuntimeError(f"Non-finite training loss at step {step}")
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
        optimizer.step()
        scheduler.step()

        if step == 1 or step % args.eval_interval == 0 or step == args.steps:
            val_loss = evaluate(model, val_examples, args.batch_size, args.seq_len,
                                device, args.eval_batches)
            print(f"step={step}/{args.steps} train_loss={loss.item():.4f} val_loss={val_loss:.4f} lr={scheduler.get_last_lr()[0]:.2e}")
            score = val_loss if math.isfinite(val_loss) else float(loss.item())
            if score < best_val or step == args.steps:
                best_val = min(best_val, score)
                payload = {
                    "config": cfg.__dict__,
                    "model": model.state_dict(),
                    "training": {
                        "step": step, "best_val_loss": best_val,
                        "mode": mode, "examples": len(examples),
                        "seed": args.seed, "optimizer": "AdamW",
                    },
                }
                tmp = output.with_suffix(output.suffix + ".tmp")
                torch.save(payload, tmp)
                tmp.replace(output)
                print(f"checkpoint_saved={output}")

    print(f"Training complete. Best validation loss: {best_val:.4f}")


if __name__ == "__main__":
    main()

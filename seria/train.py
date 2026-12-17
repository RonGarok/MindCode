import argparse
import hashlib
import json
import math
import os
import random
from contextlib import nullcontext
from pathlib import Path

import numpy as np
import torch
import yaml
import tokenizers
from torch.utils.data import DataLoader
from tqdm import tqdm

from .model import SeriaConfig, SeriaModel
from .tokenizer import load_tokenizer
from .data import TextTokenDataset, InstructionDataset


def seed_all(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def autocast_context(enabled):
    if enabled:
        return torch.autocast(device_type="cuda", dtype=torch.float16)
    return nullcontext()


def make_optimizer(model, learning_rate, weight_decay):
    decay, no_decay = [], []
    for parameter in model.parameters():
        if not parameter.requires_grad:
            continue
        (decay if parameter.ndim >= 2 else no_decay).append(parameter)
    groups = [
        {"params": decay, "weight_decay": weight_decay},
        {"params": no_decay, "weight_decay": 0.0},
    ]
    fused = torch.cuda.is_available()
    try:
        optimizer = torch.optim.AdamW(
            groups,
            lr=learning_rate,
            betas=(0.9, 0.95),
            eps=1e-8,
            fused=fused,
        )
        print(f"Optimiseur AdamW: fused={fused}")
        return optimizer
    except (TypeError, RuntimeError) as error:
        if not fused:
            raise
        print(f"AdamW fused indisponible ({error}); retour à AdamW standard.")
        return torch.optim.AdamW(
            groups, lr=learning_rate, betas=(0.9, 0.95), eps=1e-8
        )


@torch.no_grad()
def evaluate_loss(model, loader, device, amp, max_batches=None):
    was_training = model.training
    model.eval()
    losses = []
    for batch_index, (x, y) in enumerate(loader):
        if max_batches is not None and batch_index >= max_batches:
            break
        x = x.to(device, non_blocking=True)
        y = y.to(device, non_blocking=True)
        with autocast_context(amp):
            _, loss = model(x, y)
        if loss is not None and torch.isfinite(loss):
            losses.append(float(loss.item()))
    model.train(was_training)
    if not losses:
        raise RuntimeError("Aucune loss de validation valide n'a été calculée.")
    return sum(losses) / len(losses)


def save_checkpoint(path, model, optimizer, scheduler, scaler, step, phase,
                    cfg, tokenizer_path, dataset_hashes):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tokenizer_path = Path(tokenizer_path)
    tokenizer_json = tokenizer_path.read_text(encoding="utf-8")
    tokenizer_hash = sha256_file(tokenizer_path)
    sidecar_path = path.parent / "tokenizer.json"
    if sidecar_path.exists():
        existing_hash = hashlib.sha256(sidecar_path.read_bytes()).hexdigest()
        if existing_hash != tokenizer_hash:
            raise ValueError(
                f"Tokenizer déjà présent mais différent dans {sidecar_path}; "
                "refus de l'écraser."
            )
    else:
        sidecar_tmp = sidecar_path.with_suffix(".json.tmp")
        sidecar_tmp.write_text(tokenizer_json, encoding="utf-8")
        os.replace(sidecar_tmp, sidecar_path)

    payload = {
        "format_version": 3,
        "phase": phase,
        "model": model.state_dict(),
        "optimizer": optimizer.state_dict(),
        "scheduler": scheduler.state_dict(),
        "scaler": scaler.state_dict(),
        "step": int(step),
        "config": cfg,
        "tokenizer_json": tokenizer_json,
        "tokenizer_sha256": tokenizer_hash,
        "dataset_sha256": dataset_hashes,
        "environment": {
            "torch": torch.__version__,
            "numpy": np.__version__,
            "tokenizers": tokenizers.__version__,
        },
        "torch_rng": torch.get_rng_state(),
        "cuda_rng": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
        "python_rng": random.getstate(),
        "numpy_rng": np.random.get_state(),
    }

    temporary_path = path.with_suffix(path.suffix + ".tmp")
    torch.save(payload, temporary_path)
    os.replace(temporary_path, path)
    print(f"Checkpoint sauvegardé: {path} ({path.stat().st_size / 1024**3:.2f} GiB)")


def load_checkpoint(path, model, optimizer, scheduler, scaler, device, tokenizer_hash, phase, dataset_hashes):
    checkpoint = torch.load(path, map_location="cpu", weights_only=False)
    if checkpoint.get("format_version") != 3:
        raise ValueError("Format de checkpoint incompatible avec Seria v0.3.")
    if checkpoint.get("tokenizer_sha256") != tokenizer_hash:
        raise ValueError(
            "Tokenizer différent de celui du checkpoint. Reprise interrompue pour protéger les poids."
        )
    if checkpoint.get("phase") != phase:
        raise ValueError(
            f"Checkpoint de phase {checkpoint.get('phase')!r}, phase demandée {phase!r}."
        )
    if checkpoint.get("dataset_sha256") != dataset_hashes:
        raise ValueError(
            "Les fichiers du dataset ont changé depuis ce checkpoint. "
            "Reprise refusée pour éviter de mélanger deux corpus."
        )

    model.load_state_dict(checkpoint["model"], strict=True)
    optimizer.load_state_dict(checkpoint["optimizer"])
    scheduler.load_state_dict(checkpoint["scheduler"])
    scaler.load_state_dict(checkpoint.get("scaler", {}))
    torch.set_rng_state(checkpoint["torch_rng"].cpu())
    if torch.cuda.is_available() and checkpoint.get("cuda_rng") is not None:
        torch.cuda.set_rng_state_all(checkpoint["cuda_rng"])
    random.setstate(checkpoint["python_rng"])
    np.random.set_state(checkpoint["numpy_rng"])
    return int(checkpoint["step"])


def main():
    parser = argparse.ArgumentParser(description="Entraînement from scratch de Seria v0.3.")
    parser.add_argument("--config", default="configs/seria-v0.3.yaml")
    parser.add_argument("--phase", choices=("pretrain", "sft"), default="pretrain")
    parser.add_argument("--max-steps", type=int, default=None)
    parser.add_argument("--resume", default=None)
    parser.add_argument("--init-from", default=None, help="Initialiser le SFT depuis un checkpoint de préentraînement.")
    args = parser.parse_args()

    config_path = Path(args.config)
    cfg = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    model_values = dict(cfg["model"])
    training = cfg["training"]
    data_cfg = cfg["data"]
    tokenizer_cfg = cfg["tokenizer"]

    seed_all(int(training["seed"]))
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type != "cuda":
        print("AVERTISSEMENT: aucun GPU CUDA détecté; l'entraînement sera beaucoup plus lent.")
    amp = device.type == "cuda" and bool(training.get("fp16", True))

    model_cfg = SeriaConfig(
        **model_values,
        gradient_checkpointing=bool(training.get("gradient_checkpointing", True)),
    )
    model = SeriaModel(model_cfg).to(device)
    print(f"Device: {device} | paramètres entraînables: {model.parameter_count():,}")
    if torch.cuda.is_available():
        props = torch.cuda.get_device_properties(0)
        print(f"GPU: {torch.cuda.get_device_name(0)} | VRAM: {props.total_memory / 1024**3:.1f} GiB")
        if "T4" in torch.cuda.get_device_name(0):
            print("Profil T4 détecté: microbatch prudent et FP16 activé.")

    tokenizer_path = Path(tokenizer_cfg["path"])
    tokenizer, special_ids = load_tokenizer(tokenizer_path)
    if tokenizer.get_vocab_size() != model_cfg.vocab_size:
        raise ValueError(
            f"Vocabulaire tokenizer={tokenizer.get_vocab_size()}, modèle={model_cfg.vocab_size}."
        )
    tokenizer_hash = sha256_file(tokenizer_path)
    print(f"Tokenizer: {tokenizer.get_vocab_size()} tokens | SHA256: {tokenizer_hash}")

    output_dir = Path(training["output_dir"])
    output_dir.mkdir(parents=True, exist_ok=True)
    tokenizer_sidecar = output_dir / "tokenizer.json"
    if tokenizer_sidecar.exists():
        if sha256_file(tokenizer_sidecar) != tokenizer_hash:
            raise ValueError(
                f"Le tokenizer de sauvegarde {tokenizer_sidecar} est différent du tokenizer courant."
            )
    else:
        tokenizer_tmp = tokenizer_sidecar.with_suffix(".json.tmp")
        tokenizer_tmp.write_bytes(tokenizer_path.read_bytes())
        os.replace(tokenizer_tmp, tokenizer_sidecar)

    data_root = Path(data_cfg["dir"])
    if args.phase == "pretrain":
        train_path = data_root / data_cfg["pretrain_train"]
        validation_path = data_root / data_cfg["pretrain_validation"]
        cache_dir = data_cfg.get("cache_dir")
        train_dataset = TextTokenDataset(
            train_path, tokenizer, model_cfg.max_seq_len, cache_dir=cache_dir
        )
        validation_dataset = TextTokenDataset(
            validation_path, tokenizer, model_cfg.max_seq_len, cache_dir=cache_dir
        )
        learning_rate = float(training["learning_rate"])
        configured_steps = int(training["max_steps"])
    else:
        train_path = data_root / data_cfg["sft_train"]
        validation_path = data_root / data_cfg["sft_validation"]
        train_dataset = InstructionDataset(train_path, tokenizer, model_cfg.max_seq_len, special_ids)
        validation_dataset = InstructionDataset(validation_path, tokenizer, model_cfg.max_seq_len, special_ids)
        learning_rate = float(training["sft_learning_rate"])
        configured_steps = int(training["sft_max_steps"])
        if not args.init_from and not args.resume:
            raise ValueError("Pour le SFT, fournis --init-from avec le checkpoint pretraining-final.pt.")

    batch_size = int(training.get("batch_size", 1))
    grad_accum = int(training.get("grad_accum_steps", 8))
    if batch_size < 1 or grad_accum < 1:
        raise ValueError("batch_size et grad_accum_steps doivent être >= 1.")
    train_loader = DataLoader(
        train_dataset, batch_size=batch_size, shuffle=True, drop_last=(args.phase == "pretrain"),
        num_workers=int(training.get("num_workers", 0)), pin_memory=(device.type == "cuda"),
    )
    validation_loader = DataLoader(
        validation_dataset, batch_size=batch_size, shuffle=False,
        num_workers=int(training.get("num_workers", 0)), pin_memory=(device.type == "cuda"),
    )
    if len(train_loader) == 0:
        raise ValueError("DataLoader vide: vérifie les données et batch_size.")

    total_steps = int(args.max_steps or configured_steps)
    if total_steps <= 0:
        raise ValueError("--max-steps doit être strictement positif.")
    warmup_steps = min(int(training.get("warmup_steps", 300)), max(0, total_steps - 1))
    optimizer = make_optimizer(model, learning_rate, float(training.get("weight_decay", 0.1)))

    def lr_lambda(step):
        if warmup_steps and step < warmup_steps:
            return max(1e-3, (step + 1) / warmup_steps)
        progress = min(1.0, max(0.0, (step - warmup_steps) / max(1, total_steps - warmup_steps)))
        minimum_ratio = float(training.get("min_learning_rate", learning_rate * 0.1)) / learning_rate
        return minimum_ratio + (1.0 - minimum_ratio) * 0.5 * (1.0 + math.cos(math.pi * progress))

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lr_lambda)
    scaler = torch.cuda.amp.GradScaler(enabled=amp)

    dataset_hashes = {
        str(train_path): sha256_file(train_path),
        str(validation_path): sha256_file(validation_path),
    }
    start_step = 0

    if args.init_from:
        initial = torch.load(args.init_from, map_location="cpu", weights_only=False)
        if initial.get("phase") != "pretrain":
            raise ValueError("Le checkpoint --init-from doit provenir de la phase pretrain.")
        if initial.get("tokenizer_sha256") != tokenizer_hash:
            raise ValueError(
                "Le checkpoint initial n'utilise pas le tokenizer courant. "
                "Impossible de transférer ces poids en sécurité."
            )
        model.load_state_dict(initial["model"], strict=True)
        del initial
        print(f"Poids initialisés depuis: {args.init_from}")

    if args.resume:
        start_step = load_checkpoint(
            args.resume, model, optimizer, scheduler, scaler, device,
            tokenizer_hash, args.phase, dataset_hashes
        )
        print(f"Reprise depuis l'étape {start_step}")

    if start_step >= total_steps:
        raise ValueError(f"Le checkpoint est déjà à l'étape {start_step}, >= total_steps={total_steps}.")

    model.train()
    iterator = iter(train_loader)
    running_loss = 0.0
    optimizer.zero_grad(set_to_none=True)
    log_interval = max(1, int(training.get("log_interval", 10)))
    eval_interval = max(1, int(training.get("eval_interval", 250)))
    save_interval = max(1, int(training.get("save_interval", 1000)))
    max_eval_batches = training.get("max_eval_batches")

    progress_bar = tqdm(range(start_step, total_steps), desc=f"Seria v0.3 {args.phase}")
    for step_index in progress_bar:
        optimizer.zero_grad(set_to_none=True)
        for _ in range(grad_accum):
            try:
                x, y = next(iterator)
            except StopIteration:
                iterator = iter(train_loader)
                x, y = next(iterator)
            x = x.to(device, non_blocking=True)
            y = y.to(device, non_blocking=True)
            with autocast_context(amp):
                _, loss = model(x, y)
                scaled_loss = loss / grad_accum
            scaler.scale(scaled_loss).backward()
            running_loss += float(loss.detach().item())

        scaler.unscale_(optimizer)
        torch.nn.utils.clip_grad_norm_(model.parameters(), float(training.get("grad_clip", 1.0)))
        scaler.step(optimizer)
        scaler.update()
        scheduler.step()

        completed_step = step_index + 1
        if completed_step % log_interval == 0:
            recent_loss = running_loss / (log_interval * grad_accum)
            progress_bar.set_postfix(
                loss=f"{recent_loss:.4f}",
                lr=f"{scheduler.get_last_lr()[0]:.2e}",
            )
            running_loss = 0.0

        if completed_step % eval_interval == 0:
            validation_loss = evaluate_loss(
                model, validation_loader, device, amp, max_batches=max_eval_batches
            )
            perplexity = math.exp(min(validation_loss, 20.0))
            print(
                f"\nstep {completed_step}: validation_loss={validation_loss:.4f} "
                f"| perplexity={perplexity:.2f}"
            )

        if completed_step % save_interval == 0:
            save_checkpoint(
                output_dir / f"seria-{args.phase}-step-{completed_step}.pt",
                model, optimizer, scheduler, scaler, completed_step, args.phase,
                cfg, tokenizer_path, dataset_hashes,
            )

    save_checkpoint(
        output_dir / f"seria-{args.phase}-final.pt",
        model, optimizer, scheduler, scaler, total_steps, args.phase,
        cfg, tokenizer_path, dataset_hashes,
    )
    print(f"Terminé. Checkpoint final: {output_dir / f'seria-{args.phase}-final.pt'}")


if __name__ == "__main__":
    main()

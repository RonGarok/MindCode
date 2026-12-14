import argparse, math, os, random, time
from pathlib import Path
import yaml
import numpy as np
import torch
from torch.utils.data import DataLoader
from tqdm import tqdm
from .model import SeriaConfig, SeriaModel
from .tokenizer import load_tokenizer
from .data import TextTokenDataset, InstructionDataset, collate_pretrain


def seed_all(seed):
    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    if torch.cuda.is_available(): torch.cuda.manual_seed_all(seed)


def save_checkpoint(path, model, optimizer, scheduler, scaler, step, cfg):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    torch.save({
        "model": model.state_dict(), "optimizer": optimizer.state_dict(),
        "scheduler": scheduler.state_dict(), "scaler": scaler.state_dict(),
        "step": step, "config": cfg.__dict__,
        "torch_rng": torch.get_rng_state(),
        "cuda_rng": torch.cuda.get_rng_state_all() if torch.cuda.is_available() else None,
        "python_rng": random.getstate(), "numpy_rng": np.random.get_state()
    }, tmp)
    os.replace(tmp, path)


def load_checkpoint(path, model, optimizer, scheduler, scaler, device):
    ckpt = torch.load(path, map_location=device, weights_only=False)
    model.load_state_dict(ckpt["model"])
    optimizer.load_state_dict(ckpt["optimizer"])
    scheduler.load_state_dict(ckpt["scheduler"])
    if ckpt.get("scaler"): scaler.load_state_dict(ckpt["scaler"])
    torch.set_rng_state(ckpt["torch_rng"])
    if torch.cuda.is_available() and ckpt.get("cuda_rng") is not None:
        torch.cuda.set_rng_state_all(ckpt["cuda_rng"])
    random.setstate(ckpt["python_rng"]); np.random.set_state(ckpt["numpy_rng"])
    return int(ckpt["step"])


@torch.no_grad()
def evaluate_loss(model, loader, device, amp):
    model.eval(); losses=[]
    for x, y in loader:
        x=x.to(device); y=y.to(device)
        with torch.autocast(device_type="cuda", dtype=torch.float16, enabled=amp):
            _, loss=model(x, y)
        if loss is not None and torch.isfinite(loss): losses.append(loss.item())
    model.train()
    return sum(losses)/max(1,len(losses))


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--config",default="configs/seria.yaml")
    ap.add_argument("--phase",choices=["pretrain","sft"],default="pretrain")
    ap.add_argument("--max-steps",type=int,default=None)
    ap.add_argument("--resume",default=None)
    ap.add_argument("--init-from",default=None,help="Charge uniquement les poids d’un checkpoint existant.")
    args=ap.parse_args()
    cfg=yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    seed_all(cfg["training"]["seed"])
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type=="cpu": print("AVERTISSEMENT: aucun GPU CUDA détecté; entraînement très lent.")
    mc=cfg["model"]; tc=cfg["training"]; dc=cfg["data"]
    model_cfg=SeriaConfig(**mc, gradient_checkpointing=tc["gradient_checkpointing"])
    model=SeriaModel(model_cfg).to(device)
    print(f"Device: {device} | paramètres entraînables: {model.parameter_count():,}")
    if torch.cuda.is_available():
        print(f"GPU: {torch.cuda.get_device_name(0)} | VRAM: {torch.cuda.get_device_properties(0).total_memory/1024**3:.1f} GiB")
    tokenizer, special=load_tokenizer(cfg["tokenizer"]["path"])
    root=Path(dc["dir"])
    if args.phase=="pretrain":
        train_ds=TextTokenDataset(root/dc["pretrain_train"],tokenizer,mc["max_seq_len"])
        val_ds=TextTokenDataset(root/dc["pretrain_validation"],tokenizer,mc["max_seq_len"])
        train_loader=DataLoader(train_ds,batch_size=tc["batch_size"],shuffle=True,drop_last=True)
        val_loader=DataLoader(val_ds,batch_size=tc["batch_size"],shuffle=False)
        lr=tc["learning_rate"]; total=args.max_steps or tc["max_steps"]
    else:
        train_ds=InstructionDataset(root/dc["sft_train"],tokenizer,mc["max_seq_len"],special)
        val_ds=InstructionDataset(root/dc["sft_validation"],tokenizer,mc["max_seq_len"],special)
        train_loader=DataLoader(train_ds,batch_size=tc["batch_size"],shuffle=True)
        val_loader=DataLoader(val_ds,batch_size=tc["batch_size"],shuffle=False)
        lr=tc["sft_learning_rate"]; total=args.max_steps or tc["sft_max_steps"]
    if len(train_loader)==0: raise ValueError("DataLoader vide: vérifie dataset et batch_size.")
    optimizer=torch.optim.AdamW(model.parameters(),lr=lr,weight_decay=tc["weight_decay"],betas=(0.9,0.95))
    warmup=tc["warmup_steps"]
    def lr_lambda(step):
        if step<warmup: return max(1e-3,(step+1)/max(1,warmup))
        progress=min(1.0,(step-warmup)/max(1,total-warmup))
        min_ratio=tc["min_learning_rate"]/lr
        return min_ratio+(1-min_ratio)*0.5*(1+math.cos(math.pi*progress))
    scheduler=torch.optim.lr_scheduler.LambdaLR(optimizer,lr_lambda)
    scaler=torch.amp.GradScaler("cuda",enabled=(device.type=="cuda" and tc["fp16"]))
    amp=(device.type=="cuda" and tc["fp16"])
    start=0
    if args.init_from:
        initial=torch.load(args.init_from,map_location=device,weights_only=False)
        model.load_state_dict(initial["model"])
        print(f"Poids initialisés depuis {args.init_from}")
    if args.resume:
        start=load_checkpoint(args.resume,model,optimizer,scheduler,scaler,device)
        print(f"Reprise depuis l'étape {start}")
    model.train(); optimizer.zero_grad(set_to_none=True)
    iterator=iter(train_loader); running=0.0; last=time.time()
    out=Path(tc["output_dir"]); out.mkdir(parents=True,exist_ok=True)
    pbar=tqdm(range(start,total),desc=args.phase)
    for step in pbar:
        try: x,y=next(iterator)
        except StopIteration:
            iterator=iter(train_loader); x,y=next(iterator)
        x=x.to(device); y=y.to(device)
        with torch.autocast(device_type="cuda",dtype=torch.float16,enabled=amp):
            _,loss=model(x,y)
            scaled_loss=loss/tc["grad_accum_steps"]
        scaler.scale(scaled_loss).backward()
        running+=loss.item()
        if (step+1)%tc["grad_accum_steps"]==0 or step+1==total:
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(),tc["grad_clip"])
            scaler.step(optimizer); scaler.update(); optimizer.zero_grad(set_to_none=True); scheduler.step()
        if (step+1)%tc["log_interval"]==0:
            pbar.set_postfix(loss=f"{running/tc['log_interval']:.4f}",lr=f"{scheduler.get_last_lr()[0]:.2e}")
            running=0.0
        if (step+1)%tc["eval_interval"]==0:
            val=evaluate_loss(model,val_loader,device,amp)
            print(f"\nstep {step+1}: validation loss={val:.4f}")
            model.train()
        if (step+1)%tc["save_interval"]==0:
            save_checkpoint(out/f"seria-{args.phase}-step-{step+1}.pt",model,optimizer,scheduler,scaler,step+1,model_cfg)
    save_checkpoint(out/f"seria-{args.phase}-final.pt",model,optimizer,scheduler,scaler,total,model_cfg)
    print(f"Terminé. Checkpoint: {out/f'seria-{args.phase}-final.pt'}")


if __name__=="__main__": main()

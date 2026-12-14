"""Two-stage pretraining and instruction-tuning CLI for Seria v0.2."""
from __future__ import annotations
import argparse, math, random
from collections import deque
from pathlib import Path
import torch
from .data import load_instruction_jsonl, load_pretraining_text, make_instruction_batch, make_instruction_batch_from_examples
from .model import ModelConfig, SeriaV02
from .tokenizer import SeriaBPETokenizer

def configure_cpu(threads):
    if threads>0: torch.set_num_threads(threads)
    try: torch.set_num_interop_threads(1)
    except RuntimeError: pass

def save_checkpoint(path,model,tokenizer_path,step,best_loss,stage):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    payload={"format_version":2,"config":model.cfg.to_dict(),"model":model.state_dict(),
             "training":{"step":step,"best_val_loss":best_loss,"stage":stage},
             "tokenizer":str(tokenizer_path)}
    tmp=path.with_suffix(path.suffix+".tmp"); torch.save(payload,tmp); tmp.replace(path)

def train_tokenizer(args):
    tok=SeriaBPETokenizer.train(args.input,args.vocab_size,args.min_frequency); tok.save(args.output)
    print(f"tokenizer_saved={args.output} vocab_size={tok.vocab_size} bos={tok.bos_token_id} eos={tok.eos_token_id} pad={tok.pad_token_id}")

def sample_pretraining_batch(token_ids, batch_size, seq_len, generator):
    """Vectorized next-token batch sampling from one pre-tokenized tensor."""
    if token_ids.ndim != 1 or token_ids.numel() <= seq_len:
        raise ValueError("token_ids must be 1D and longer than seq_len")
    if batch_size < 1 or seq_len < 1:
        raise ValueError("batch_size and seq_len must be positive")
    starts = torch.randint(
        0, token_ids.numel() - seq_len, (batch_size,),
        generator=generator, device=token_ids.device,
    )
    offsets = torch.arange(seq_len + 1, device=token_ids.device)
    chunks = token_ids[starts[:, None] + offsets[None, :]]
    return chunks[:, :-1], chunks[:, 1:]


def evaluate_pretraining_loss(model, token_ids, seq_len, eval_batches):
    """Use fixed, evenly spaced validation windows for comparable measurements."""
    model.eval()
    max_start = token_ids.numel() - seq_len - 1
    if max_start < 0:
        raise ValueError("Validation corpus is shorter than one sequence")
    count = min(max(1, eval_batches), max_start + 1)
    starts = torch.linspace(
        0, max_start, steps=count, device=token_ids.device
    ).round().long().unique()
    offsets = torch.arange(seq_len + 1, device=token_ids.device)
    chunks = token_ids[starts[:, None] + offsets[None, :]]
    with torch.inference_mode():
        _, loss = model(chunks[:, :-1], chunks[:, 1:])
    return float(loss.item())


def train_pretrain(args):
    configure_cpu(args.cpu_threads); random.seed(args.seed); torch.manual_seed(args.seed)
    text=load_pretraining_text(args.input); tok=SeriaBPETokenizer.from_file(args.tokenizer)
    ids=tok.encode(text,add_bos=True,add_eos=True)
    val_text=load_pretraining_text(args.validation_input)
    val_ids=tok.encode(val_text,add_bos=True,add_eos=True)
    if len(ids)<args.seq_len+1 or len(val_ids)<args.seq_len+1:
        raise ValueError("Training and validation corpora must each contain at least one full sequence")
    cfg=ModelConfig(vocab_size=tok.vocab_size,max_seq_len=args.seq_len,bos_token_id=tok.bos_token_id,
                    eos_token_id=tok.eos_token_id,pad_token_id=tok.pad_token_id)
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    train_tensor=torch.tensor(ids,dtype=torch.long,device=device)
    val_tensor=torch.tensor(val_ids,dtype=torch.long,device=device)
    model=SeriaV02(cfg).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=args.lr,weight_decay=args.weight_decay)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,T_max=args.steps)
    generator=torch.Generator(device=device).manual_seed(args.seed)
    best=math.inf
    for step in range(1,args.steps+1):
        model.train()
        x,y=sample_pretraining_batch(train_tensor,args.batch_size,args.seq_len,generator)
        optimizer.zero_grad(set_to_none=True); _,loss=model(x,y)
        if loss is None or not torch.isfinite(loss): raise RuntimeError(f"Non-finite pretraining loss at step {step}")
        loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(),1.0); optimizer.step(); scheduler.step()
        if step==1 or step%args.eval_interval==0 or step==args.steps:
            score=evaluate_pretraining_loss(model,val_tensor,args.seq_len,args.eval_batches)
            print(f"stage=pretrain step={step}/{args.steps} train_loss={loss.item():.4f} val_loss={score:.4f}",flush=True)
            if score<best: best=score; save_checkpoint(args.output,model,args.tokenizer,step,best,"pretrain")

def evaluate_instruction_loss(model,examples,batch_size,seq_len,pad_id,device):
    """Deterministic token-weighted validation over every held-out example."""
    model.eval(); total_loss=0.0; total_tokens=0
    rng=random.Random(0)
    with torch.inference_mode():
        for offset in range(0,len(examples),batch_size):
            batch=examples[offset:offset+batch_size]
            x,y=make_instruction_batch_from_examples(batch,seq_len,pad_id,device,rng)
            _,loss=model(x,y)
            count=int((y!=-100).sum().item())
            total_loss += float(loss.item())*count
            total_tokens += count
    if total_tokens==0: raise RuntimeError("Validation set contains no supervised tokens")
    return total_loss/total_tokens

def train_finetune(args):
    configure_cpu(args.cpu_threads); random.seed(args.seed); torch.manual_seed(args.seed)
    tok=SeriaBPETokenizer.from_file(args.tokenizer); examples=load_instruction_jsonl(args.input,tok)
    rng=random.Random(args.seed); rng.shuffle(examples); train=examples
    val=load_instruction_jsonl(args.validation_input,tok)
    if len(train)<args.batch_size*4:
        raise ValueError(f"Instruction training set is too small: {len(train)} examples")
    if len(val)<args.batch_size:
        raise ValueError(f"Instruction validation set is too small: {len(val)} examples")
    device=torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if args.init:
        payload=torch.load(args.init,map_location="cpu",weights_only=True)
        if payload.get("format_version")!=2: raise ValueError("--init must be a Seria v0.2 checkpoint")
        cfg=ModelConfig(**payload["config"])
        if cfg.vocab_size!=tok.vocab_size or cfg.bos_token_id!=tok.bos_token_id or cfg.eos_token_id!=tok.eos_token_id:
            raise ValueError("Checkpoint and tokenizer vocabulary/special-token IDs do not match")
        model=SeriaV02(cfg); model.load_state_dict(payload["model"])
    else:
        cfg=ModelConfig(vocab_size=tok.vocab_size,max_seq_len=args.seq_len,bos_token_id=tok.bos_token_id,
                        eos_token_id=tok.eos_token_id,pad_token_id=tok.pad_token_id); model=SeriaV02(cfg)
    model.to(device); optimizer=torch.optim.AdamW(model.parameters(),lr=args.lr,weight_decay=args.weight_decay)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,T_max=args.steps); best=math.inf
    recent_losses=deque(maxlen=max(1,args.log_window)); stale_evals=0
    for step in range(1,args.steps+1):
        model.train(); x,y=make_instruction_batch(train,args.batch_size,cfg.max_seq_len,cfg.pad_token_id,device,rng)
        optimizer.zero_grad(set_to_none=True); _,loss=model(x,y)
        if loss is None or not torch.isfinite(loss): raise RuntimeError(f"Non-finite fine-tuning loss at step {step}")
        loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(),1.0); optimizer.step(); scheduler.step()
        recent_losses.append(float(loss.item()))
        if step==1 or step%args.eval_interval==0 or step==args.steps:
            score=evaluate_instruction_loss(model,val,args.batch_size,cfg.max_seq_len,cfg.pad_token_id,device)
            train_score=sum(recent_losses)/len(recent_losses)
            print(f"stage=finetune step={step}/{args.steps} train_loss={train_score:.4f} val_loss={score:.4f} val_examples={len(val)}",flush=True)
            if score<best:
                best=score; stale_evals=0
                save_checkpoint(args.output,model,args.tokenizer,step,best,"finetune")
            else:
                stale_evals+=1
                if args.early_stopping_patience>0 and stale_evals>=args.early_stopping_patience:
                    print(f"stage=finetune early_stopping step={step} best_val_loss={best:.4f}",flush=True)
                    break

def main():
    parser=argparse.ArgumentParser(description="Seria v0.2 training pipeline"); sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("tokenizer"); p.add_argument("--input",nargs="+",required=True); p.add_argument("--output",default="tokenizers/seria-bpe-4096.json"); p.add_argument("--vocab-size",type=int,default=4096); p.add_argument("--min-frequency",type=int,default=2); p.set_defaults(func=train_tokenizer)
    for name,func in (("pretrain",train_pretrain),("finetune",train_finetune)):
        p=sub.add_parser(name); p.add_argument("--input",required=True); p.add_argument("--validation-input",required=True); p.add_argument("--tokenizer",required=True); p.add_argument("--steps",type=int,default=1000); p.add_argument("--batch-size",type=int,default=2); p.add_argument("--seq-len",type=int,default=512); p.add_argument("--lr",type=float,default=1e-4); p.add_argument("--weight-decay",type=float,default=0.1); p.add_argument("--eval-interval",type=int,default=100); p.add_argument("--eval-batches",type=int,default=4); p.add_argument("--cpu-threads",type=int,default=2); p.add_argument("--seed",type=int,default=42); p.add_argument("--log-window",type=int,default=50); p.add_argument("--early-stopping-patience",type=int,default=4); p.add_argument("--output",default="checkpoints/seria-v02.pt"); p.set_defaults(func=func)
        if name=="finetune": p.add_argument("--init",default="")
    args=parser.parse_args(); args.func(args)
if __name__=="__main__": main()

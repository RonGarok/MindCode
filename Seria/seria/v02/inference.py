"""Checkpoint loader and text-generation helper for Seria v0.2."""
from __future__ import annotations
from pathlib import Path
import torch
from .model import ModelConfig, SeriaV02
from .tokenizer import SeriaBPETokenizer

class SeriaV02Runner:
    def __init__(self, model: SeriaV02, tokenizer: SeriaBPETokenizer, device="cpu"):
        if model.cfg.vocab_size != tokenizer.vocab_size:
            raise ValueError("Model and tokenizer vocabulary sizes differ")
        if (model.cfg.bos_token_id,model.cfg.eos_token_id,model.cfg.pad_token_id) != (tokenizer.bos_token_id,tokenizer.eos_token_id,tokenizer.pad_token_id):
            raise ValueError("Model and tokenizer special-token IDs differ")
        self.model=model.to(device).eval(); self.tokenizer=tokenizer; self.device=torch.device(device)

    @classmethod
    def from_checkpoint(cls, checkpoint, tokenizer_path=None, device="cpu"):
        payload=torch.load(checkpoint,map_location="cpu",weights_only=True)
        if payload.get("format_version")!=2: raise ValueError("Not a Seria v0.2 checkpoint")
        tok_path=tokenizer_path or payload.get("tokenizer")
        if not tok_path: raise ValueError("Checkpoint does not identify its tokenizer")
        tok=SeriaBPETokenizer.from_file(tok_path); cfg=ModelConfig(**payload["config"])
        model=SeriaV02(cfg); model.load_state_dict(payload["model"])
        return cls(model,tok,device)

    @torch.no_grad()
    def generate(self,prompt,max_new_tokens=128,temperature=0.7,top_k=40):
        ids=self.tokenizer.encode(prompt,add_bos=True)
        if not ids: ids=[self.tokenizer.bos_token_id]
        if len(ids)>self.model.cfg.max_seq_len: ids=ids[-self.model.cfg.max_seq_len:]
        x=torch.tensor([ids],dtype=torch.long,device=self.device)
        output=self.model.generate(x,max_new_tokens=max_new_tokens,temperature=temperature,top_k=top_k)
        return self.tokenizer.decode(output[0,len(ids):].tolist())

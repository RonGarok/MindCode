"""Compact causal Transformer for Seria v0.2."""
from __future__ import annotations
from dataclasses import asdict, dataclass
import torch
from torch import nn
from torch.nn import functional as F

@dataclass(frozen=True)
class ModelConfig:
    vocab_size: int = 4096
    d_model: int = 256
    n_heads: int = 4
    n_layers: int = 4
    d_ff: int = 768
    max_seq_len: int = 512
    dropout: float = 0.1
    bos_token_id: int = 1
    eos_token_id: int = 2
    pad_token_id: int = 0

    def validate(self):
        if self.d_model <= 0 or self.n_heads <= 0 or self.d_model % self.n_heads:
            raise ValueError("d_model must be positive and divisible by n_heads")
        if min(self.vocab_size, self.n_layers, self.d_ff, self.max_seq_len) <= 0:
            raise ValueError("Model dimensions must be positive")
        ids = (self.bos_token_id, self.eos_token_id, self.pad_token_id)
        if any(i < 0 or i >= self.vocab_size for i in ids) or len(set(ids)) != 3:
            raise ValueError("BOS, EOS and PAD IDs must be distinct valid vocabulary IDs")

    def to_dict(self): return asdict(self)

class CausalSelfAttention(nn.Module):
    def __init__(self, cfg):
        super().__init__(); self.heads=cfg.n_heads; self.head_dim=cfg.d_model//cfg.n_heads
        self.qkv=nn.Linear(cfg.d_model,3*cfg.d_model,bias=False)
        self.proj=nn.Linear(cfg.d_model,cfg.d_model,bias=False); self.dropout=nn.Dropout(cfg.dropout)
    def forward(self,x):
        b,t,c=x.shape; q,k,v=self.qkv(x).chunk(3,dim=-1); shape=(b,t,self.heads,self.head_dim)
        q,k,v=(z.view(shape).transpose(1,2) for z in (q,k,v))
        y=F.scaled_dot_product_attention(q,k,v,is_causal=True,dropout_p=self.dropout.p if self.training else 0.0)
        return self.dropout(self.proj(y.transpose(1,2).contiguous().view(b,t,c)))

class Block(nn.Module):
    def __init__(self,cfg):
        super().__init__(); self.norm1=nn.LayerNorm(cfg.d_model); self.attn=CausalSelfAttention(cfg)
        self.norm2=nn.LayerNorm(cfg.d_model)
        self.mlp=nn.Sequential(nn.Linear(cfg.d_model,cfg.d_ff),nn.GELU(),nn.Linear(cfg.d_ff,cfg.d_model),nn.Dropout(cfg.dropout))
    def forward(self,x):
        x=x+self.attn(self.norm1(x)); return x+self.mlp(self.norm2(x))

class SeriaV02(nn.Module):
    def __init__(self,cfg: ModelConfig):
        super().__init__(); cfg.validate(); self.cfg=cfg
        self.token_emb=nn.Embedding(cfg.vocab_size,cfg.d_model); self.pos_emb=nn.Embedding(cfg.max_seq_len,cfg.d_model)
        self.blocks=nn.Sequential(*(Block(cfg) for _ in range(cfg.n_layers))); self.norm=nn.LayerNorm(cfg.d_model)
        self.head=nn.Linear(cfg.d_model,cfg.vocab_size,bias=False); self.head.weight=self.token_emb.weight
        self.apply(self._init_weights)
    @staticmethod
    def _init_weights(module):
        if isinstance(module,(nn.Linear,nn.Embedding)):
            nn.init.normal_(module.weight,mean=0.0,std=0.02)
            if isinstance(module,nn.Linear) and module.bias is not None: nn.init.zeros_(module.bias)
    def forward(self,idx,targets=None):
        if idx.ndim!=2 or idx.size(1)<1: raise ValueError("idx must be non-empty [batch, sequence]")
        if idx.size(1)>self.cfg.max_seq_len: raise ValueError("Sequence exceeds max_seq_len")
        pos=torch.arange(idx.size(1),device=idx.device); x=self.token_emb(idx)+self.pos_emb(pos)[None,:,:]
        logits=self.head(self.norm(self.blocks(x))); loss=None
        if targets is not None:
            if targets.shape!=idx.shape: raise ValueError("targets must match idx shape")
            if not torch.any(targets!=-100): raise ValueError("No trainable labels in targets")
            loss=F.cross_entropy(logits.reshape(-1,logits.size(-1)),targets.reshape(-1),ignore_index=-100)
        return logits,loss
    @torch.no_grad()
    def generate(self,idx,max_new_tokens=128,temperature=0.7,top_k=40):
        if idx.ndim!=2 or idx.size(1)==0: raise ValueError("idx must be non-empty [batch, sequence]")
        was_training=self.training; self.eval()
        try:
            temperature=max(float(temperature),0.05)
            for _ in range(max(0,int(max_new_tokens))):
                logits,_=self(idx[:,-self.cfg.max_seq_len:]); logits=logits[:,-1,:]/temperature
                if top_k and 0<top_k<logits.size(-1):
                    threshold=torch.topk(logits,int(top_k),dim=-1).values[:,-1:]; logits=logits.masked_fill(logits<threshold,-torch.inf)
                nxt=logits.argmax(dim=-1,keepdim=True) if temperature<=0.050001 else torch.multinomial(F.softmax(logits,dim=-1),1)
                idx=torch.cat((idx,nxt),dim=1)
                if torch.all(nxt==self.cfg.eos_token_id): break
            return idx
        finally: self.train(was_training)

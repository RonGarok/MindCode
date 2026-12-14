"""JSONL instruction loading and loss-masked batches."""
from __future__ import annotations
import json, random
from pathlib import Path
from .tokenizer import SeriaBPETokenizer

def load_instruction_jsonl(path,tokenizer: SeriaBPETokenizer):
    examples=[]
    with Path(path).open("r",encoding="utf-8-sig") as stream:
        for line_no,line in enumerate(stream,1):
            if not line.strip(): continue
            try: obj=json.loads(line)
            except json.JSONDecodeError as exc: raise ValueError(f"Invalid JSON line {line_no}: {exc}") from exc
            if not isinstance(obj,dict): raise ValueError(f"Line {line_no} must be an object")
            if isinstance(obj.get("prompt"),str) and isinstance(obj.get("completion"),str):
                prompt,completion=obj["prompt"],obj["completion"]
            elif isinstance(obj.get("messages"),list):
                messages=obj["messages"]
                if not messages or not isinstance(messages[-1],dict) or messages[-1].get("role")!="assistant":
                    raise ValueError(f"Line {line_no}: messages must end with assistant")
                parts=[]
                for msg in messages[:-1]:
                    if isinstance(msg,dict):
                        role=str(msg.get("role","user")).upper()
                        if role in {"SYSTEM","USER","ASSISTANT","DEVELOPER"}:
                            parts.append(f"### {role}\n{str(msg.get('content',''))}\n")
                prompt="".join(parts)+"### ASSISTANT\n"
                completion=str(messages[-1].get("content",""))
            else: raise ValueError(f"Line {line_no}: expected prompt/completion or messages")
            if completion.strip():
                p=tokenizer.encode(prompt,add_bos=True)
                c=tokenizer.encode(completion,add_eos=True)
                if p and c: examples.append((p,c))
    if len(examples)<2: raise ValueError("At least two non-empty instruction examples are required")
    return examples

def make_instruction_batch_from_examples(selected,seq_len,pad_id,device="cpu",rng=None):
    """Pack a fixed set of examples and trim padding to the longest sequence in this batch."""
    if not selected or seq_len<2: raise ValueError("Invalid batch arguments")
    rng=rng or random
    rows=[]
    for prompt,completion in selected:
        tokens=prompt+completion
        prompt_len=len(prompt)
        completion_len=len(completion)
        if not prompt or not completion: raise ValueError("Prompt and completion must be non-empty")
        if len(tokens)<=seq_len+1:
            start=0
        elif completion_len<=seq_len:
            start=max(0,prompt_len+completion_len-1-seq_len)
        else:
            start=rng.randint(prompt_len-1,len(tokens)-seq_len-1)
        chunk=tokens[start:start+seq_len+1]
        x=chunk[:-1]
        global_first_target=start+1
        labels=[token if global_first_target+i>=prompt_len else -100 for i,token in enumerate(chunk[1:])]
        if not any(label!=-100 for label in labels):
            raise RuntimeError("Sampler produced no completion labels")
        rows.append((x,labels))
    max_len=max(len(x) for x,_ in rows)
    xs=[]; ys=[]
    for x,labels in rows:
        missing=max_len-len(x)
        xs.append(x+[pad_id]*missing)
        ys.append(labels+[-100]*missing)
    import torch
    return torch.tensor(xs,dtype=torch.long,device=device),torch.tensor(ys,dtype=torch.long,device=device)

def make_instruction_batch(examples,batch_size,seq_len,pad_id,device="cpu",rng=None):
    """Sample response-focused windows; dynamically trim batch padding."""
    if not examples or batch_size<1 or seq_len<2: raise ValueError("Invalid batch arguments")
    rng=rng or random
    selected=[rng.choice(examples) for _ in range(batch_size)]
    return make_instruction_batch_from_examples(selected,seq_len,pad_id,device,rng)
def load_pretraining_text(path):
    text=Path(path).read_text(encoding="utf-8")
    if len(text.strip())<100: raise ValueError("Pretraining corpus too small; supply substantial licensed text")
    return text

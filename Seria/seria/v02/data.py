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

def make_instruction_batch(examples,batch_size,seq_len,pad_id,device="cpu",rng=None):
    """Sample response-focused windows and supervise every visible response token."""
    if not examples or batch_size<1 or seq_len<2: raise ValueError("Invalid batch arguments")
    rng=rng or random
    xs=[]; ys=[]
    for _ in range(batch_size):
        prompt,completion=rng.choice(examples)
        tokens=prompt+completion
        prompt_len=len(prompt)
        completion_len=len(completion)

        # Keep the entire completion whenever it fits. Use the remaining window
        # for the most recent prompt context instead of randomly dropping the
        # beginning of short answers.
        if len(tokens)<=seq_len+1:
            start=0
        elif completion_len<=seq_len:
            start=max(0,prompt_len+completion_len-1-seq_len)
        else:
            # For long answers, sample a response window while retaining at
            # least the token immediately before the supervised response span.
            start=rng.randint(prompt_len-1,len(tokens)-seq_len-1)

        chunk=tokens[start:start+seq_len+1]
        x=chunk[:-1]
        global_first_target=start+1
        labels=[
            token if global_first_target+i>=prompt_len else -100
            for i,token in enumerate(chunk[1:])
        ]
        valid=min(len(x),seq_len)
        x=x[:seq_len]
        labels=labels[:seq_len]
        if valid<seq_len:
            x += [pad_id]*(seq_len-valid)
            labels += [-100]*(seq_len-valid)
        if not any(label!=-100 for label in labels):
            raise RuntimeError("Sampler produced no completion labels")
        xs.append(x); ys.append(labels)
    import torch
    return torch.tensor(xs,dtype=torch.long,device=device),torch.tensor(ys,dtype=torch.long,device=device)

def load_pretraining_text(path):
    text=Path(path).read_text(encoding="utf-8")
    if len(text.strip())<100: raise ValueError("Pretraining corpus too small; supply substantial licensed text")
    return text

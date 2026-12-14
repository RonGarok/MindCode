import json
from pathlib import Path
import torch
from torch.utils.data import Dataset


def normalize_instruction(obj, line_no=None):
    where = f" ligne {line_no}" if line_no else ""
    if not isinstance(obj, dict):
        raise ValueError(f"Exemple{where}: objet JSON attendu")
    if "messages" in obj and isinstance(obj["messages"], list):
        users, assistants = [], []
        for m in obj["messages"]:
            if not isinstance(m, dict):
                continue
            role = str(m.get("role", "")).lower()
            content = str(m.get("content", m.get("text", ""))).strip()
            if role in ("user", "human"):
                users.append(content)
            elif role in ("assistant", "bot"):
                assistants.append(content)
        if users and assistants:
            return "\n".join(users), "\n".join(assistants)
    pairs = [
        ("prompt", "completion"), ("instruction", "output"),
        ("instruction", "response"), ("question", "answer"),
        ("input", "output"), ("user", "assistant")
    ]
    for a, b in pairs:
        if a in obj and b in obj:
            prompt, completion = str(obj[a]).strip(), str(obj[b]).strip()
            if prompt and completion:
                return prompt, completion
    raise ValueError(f"Format d'instruction non reconnu{where}: clés={list(obj)}")


class TextTokenDataset(Dataset):
    def __init__(self, path, tokenizer, seq_len):
        self.path = Path(path)
        self.seq_len = seq_len
        text = self.path.read_text(encoding="utf-8")
        ids = tokenizer.encode(text).ids
        if len(ids) < seq_len + 1:
            raise ValueError(f"{self.path}: {len(ids)} tokens, il en faut au moins {seq_len + 1}")
        self.tokens = torch.tensor(ids, dtype=torch.int32)

    def __len__(self):
        return max(1, (len(self.tokens) - 1) // self.seq_len)

    def __getitem__(self, index):
        start = index * self.seq_len
        if start + self.seq_len + 1 > len(self.tokens):
            start = max(0, len(self.tokens) - self.seq_len - 1)
        chunk = self.tokens[start:start + self.seq_len + 1].long()
        return chunk[:-1], chunk[1:]


class InstructionDataset(Dataset):
    def __init__(self, path, tokenizer, seq_len, ids):
        self.items = []
        self.tokenizer = tokenizer
        self.seq_len = seq_len
        self.ids = ids
        for line_no, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: JSON invalide: {exc}") from exc
            prompt, completion = normalize_instruction(obj, line_no)
            prompt_ids = tokenizer.encode("[USER]\n" + prompt + "\n[ASSISTANT]\n").ids
            answer_ids = tokenizer.encode(completion).ids + [ids["[EOS]"]]
            input_ids = prompt_ids + answer_ids
            if len(input_ids) > seq_len:
                # Préserver la fin de la réponse, couper d'abord le prompt.
                keep_answer = min(len(answer_ids), seq_len - 2)
                answer_ids = answer_ids[:keep_answer]
                prompt_ids = prompt_ids[-(seq_len - len(answer_ids)):]
                input_ids = prompt_ids + answer_ids
            if len(input_ids) >= 2:
                labels = [-100] * max(0, len(prompt_ids) - 1) + input_ids[len(prompt_ids):]
                labels = labels[:len(input_ids) - 1]
                self.items.append((input_ids[:-1], labels))
        if not self.items:
            raise ValueError(f"Aucun exemple d'instruction valide dans {path}")

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        x, y = self.items[index]
        pad_id = self.ids["[PAD]"]
        pad = self.seq_len - len(x)
        x = x + [pad_id] * pad
        y = y + [-100] * pad
        return torch.tensor(x), torch.tensor(y)


def collate_pretrain(batch):
    return torch.stack([x for x, _ in batch]), torch.stack([y for _, y in batch])

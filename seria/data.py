import json
from pathlib import Path
import torch
from torch.utils.data import Dataset


def normalize_instruction(obj, line_no=None):
    where = f" ligne {line_no}" if line_no else ""
    if not isinstance(obj, dict):
        raise ValueError(f"Exemple{where}: objet JSON attendu")
    if isinstance(obj.get("messages"), list):
        users, assistants = [], []
        for message in obj["messages"]:
            if not isinstance(message, dict):
                continue
            role = str(message.get("role", "")).lower()
            content = str(message.get("content", message.get("text", ""))).strip()
            if role in ("user", "human"):
                users.append(content)
            elif role in ("assistant", "bot"):
                assistants.append(content)
        if users and assistants:
            return "\n".join(users), "\n".join(assistants)

    pairs = (
        ("prompt", "completion"),
        ("instruction", "output"),
        ("instruction", "response"),
        ("question", "answer"),
        ("input", "output"),
        ("user", "assistant"),
    )
    for input_key, output_key in pairs:
        if input_key in obj and output_key in obj:
            prompt = str(obj[input_key]).strip()
            completion = str(obj[output_key]).strip()
            if prompt and completion:
                return prompt, completion
    raise ValueError(f"Format d'instruction non reconnu{where}: clés={list(obj)}")


class TextTokenDataset(Dataset):
    def __init__(self, path, tokenizer, seq_len):
        self.path = Path(path)
        self.seq_len = int(seq_len)
        if not self.path.is_file():
            raise FileNotFoundError(f"Corpus introuvable: {self.path}")
        text = self.path.read_text(encoding="utf-8")
        token_ids = tokenizer.encode(text).ids
        if len(token_ids) < self.seq_len + 1:
            raise ValueError(
                f"{self.path}: {len(token_ids)} tokens; il en faut au moins {self.seq_len + 1}"
            )
        self.tokens = torch.tensor(token_ids, dtype=torch.long)
        last_start = len(self.tokens) - self.seq_len - 1
        self.starts = list(range(0, last_start + 1, self.seq_len))
        if self.starts[-1] != last_start and last_start - self.starts[-1] > 0:
            self.starts.append(last_start)

    def __len__(self):
        return len(self.starts)

    def __getitem__(self, index):
        start = self.starts[index]
        chunk = self.tokens[start:start + self.seq_len + 1]
        return chunk[:-1], chunk[1:]


class InstructionDataset(Dataset):
    def __init__(self, path, tokenizer, seq_len, special_ids):
        self.items = []
        self.seq_len = int(seq_len)
        self.special_ids = special_ids
        path = Path(path)
        if not path.is_file():
            raise FileNotFoundError(f"Fichier d'instructions introuvable: {path}")

        for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no}: JSON invalide: {exc}") from exc

            prompt, completion = normalize_instruction(obj, line_no)
            prompt_ids = tokenizer.encode(
                "[USER]\n" + prompt + "\n[ASSISTANT]\n"
            ).ids
            answer_ids = tokenizer.encode(completion).ids + [special_ids["[EOS]"]]

            # x et y ont au plus seq_len positions, donc input_ids peut en avoir seq_len + 1.
            max_input_len = self.seq_len + 1
            if len(answer_ids) > max_input_len - 1:
                answer_ids = answer_ids[:max_input_len - 1]
                answer_ids[-1] = special_ids["[EOS]"]

            prompt_budget = max_input_len - len(answer_ids)
            if len(prompt_ids) > prompt_budget:
                prompt_ids = prompt_ids[-prompt_budget:]
            input_ids = prompt_ids + answer_ids

            if len(prompt_ids) == 0 or len(answer_ids) == 0 or len(input_ids) < 2:
                continue

            labels = (
                [-100] * (len(prompt_ids) - 1)
                + input_ids[len(prompt_ids):]
            )
            labels = labels[:len(input_ids) - 1]
            x = input_ids[:-1]
            y = labels

            pad_count = self.seq_len - len(x)
            if pad_count < 0:
                raise RuntimeError("Erreur interne: séquence d'instruction trop longue")
            x += [special_ids["[PAD]"]] * pad_count
            y += [-100] * pad_count
            self.items.append((torch.tensor(x, dtype=torch.long), torch.tensor(y, dtype=torch.long)))

        if not self.items:
            raise ValueError(f"Aucun exemple d'instruction valide dans {path}")

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        return self.items[index]


def collate_pretrain(batch):
    return torch.stack([item[0] for item in batch]), torch.stack([item[1] for item in batch])

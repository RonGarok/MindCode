import hashlib
import json
import os
from pathlib import Path

import numpy as np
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


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class TextTokenDataset(Dataset):
    """Tokenise ligne par ligne et conserve les IDs dans un cache binaire mémoire-mappé."""

    def __init__(self, path, tokenizer, seq_len, cache_dir=None):
        self.path = Path(path)
        self.seq_len = int(seq_len)
        if not self.path.is_file():
            raise FileNotFoundError(f"Corpus introuvable: {self.path}")
        if self.seq_len < 2:
            raise ValueError("seq_len doit être >= 2")

        tokenizer_json = tokenizer.to_str()
        tokenizer_hash = hashlib.sha256(tokenizer_json.encode("utf-8")).hexdigest()
        text_hash = _sha256(self.path)
        cache_root = Path(cache_dir) if cache_dir else self.path.parent / ".seria-cache"
        cache_root.mkdir(parents=True, exist_ok=True)
        cache_path = cache_root / (
            f"{self.path.stem}-{text_hash[:12]}-{tokenizer_hash[:12]}.u16"
        )

        if not cache_path.exists():
            temporary = cache_path.with_suffix(cache_path.suffix + ".tmp")
            token_count = 0
            with self.path.open("r", encoding="utf-8") as source, temporary.open("wb") as target:
                for line in source:
                    ids = tokenizer.encode(line).ids
                    if ids:
                        values = np.asarray(ids, dtype=np.uint16)
                        values.tofile(target)
                        token_count += len(ids)
            if token_count < self.seq_len + 1:
                temporary.unlink(missing_ok=True)
                raise ValueError(
                    f"{self.path}: {token_count} tokens; il en faut au moins {self.seq_len + 1}"
                )
            os.replace(temporary, cache_path)

        byte_size = cache_path.stat().st_size
        if byte_size % np.dtype(np.uint16).itemsize:
            raise ValueError(f"Cache tokenisé corrompu: {cache_path}")
        self.token_count = byte_size // np.dtype(np.uint16).itemsize
        if self.token_count < self.seq_len + 1:
            raise ValueError(
                f"{self.path}: {self.token_count} tokens; il en faut au moins {self.seq_len + 1}"
            )
        self.tokens = np.memmap(cache_path, dtype=np.uint16, mode="r")
        last_start = self.token_count - self.seq_len - 1
        self.starts = list(range(0, last_start + 1, self.seq_len))
        if self.starts[-1] != last_start and last_start - self.starts[-1] > 0:
            self.starts.append(last_start)
        print(
            f"Dataset {self.path.name}: {self.token_count:,} tokens "
            f"| {len(self.starts):,} séquences | cache {cache_path}"
        )

    def __len__(self):
        return len(self.starts)

    def __getitem__(self, index):
        start = self.starts[index]
        values = np.asarray(self.tokens[start:start + self.seq_len + 1], dtype=np.int64)
        chunk = torch.from_numpy(values.copy())
        return chunk[:-1], chunk[1:]


class InstructionDataset(Dataset):
    def __init__(self, path, tokenizer, seq_len, special_ids):
        self.items = []
        self.seq_len = int(seq_len)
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

            max_input_len = self.seq_len + 1
            if len(answer_ids) > max_input_len - 1:
                answer_ids = answer_ids[:max_input_len - 1]
                answer_ids[-1] = special_ids["[EOS]"]

            prompt_budget = max_input_len - len(answer_ids)
            if len(prompt_ids) > prompt_budget:
                prompt_ids = prompt_ids[-prompt_budget:]
            input_ids = prompt_ids + answer_ids

            if not prompt_ids or not answer_ids or len(input_ids) < 2:
                continue

            labels = [-100] * (len(prompt_ids) - 1) + input_ids[len(prompt_ids):]
            labels = labels[:len(input_ids) - 1]
            x = input_ids[:-1]
            y = labels

            pad_count = self.seq_len - len(x)
            if pad_count < 0:
                raise RuntimeError("Erreur interne: séquence d'instruction trop longue")
            x += [special_ids["[PAD]"]] * pad_count
            y += [-100] * pad_count
            self.items.append(
                (torch.tensor(x, dtype=torch.long), torch.tensor(y, dtype=torch.long))
            )

        if not self.items:
            raise ValueError(f"Aucun exemple d'instruction valide dans {path}")

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        return self.items[index]


def collate_pretrain(batch):
    return torch.stack([item[0] for item in batch]), torch.stack([item[1] for item in batch])

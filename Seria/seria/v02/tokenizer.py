"""BPE tokenizer wrapper for Seria v0.2."""
from __future__ import annotations
from pathlib import Path
from tokenizers import Tokenizer, models, pre_tokenizers, decoders, trainers

SPECIAL_TOKENS = ["<|pad|>", "<|bos|>", "<|eos|>", "<|unk|>"]

class SeriaBPETokenizer:
    def __init__(self, backend: Tokenizer):
        self.backend = backend
        self.pad_token_id = self._required_id("<|pad|>")
        self.bos_token_id = self._required_id("<|bos|>")
        self.eos_token_id = self._required_id("<|eos|>")
        self.unk_token_id = self._required_id("<|unk|>")
        self.vocab_size = backend.get_vocab_size(with_added_tokens=True)

    def _required_id(self, token: str) -> int:
        value = self.backend.token_to_id(token)
        if value is None: raise ValueError(f"Missing special token: {token}")
        return value

    @classmethod
    def train(cls, files: list[str | Path], vocab_size: int = 4096, min_frequency: int = 2):
        paths = [str(Path(p)) for p in files]
        if vocab_size < 260: raise ValueError("vocab_size must be at least 260 (256 byte symbols plus four special tokens)")
        if not paths or any(not Path(p).is_file() for p in paths): raise FileNotFoundError("Tokenizer input file missing")
        backend = Tokenizer(models.BPE(unk_token="<|unk|>"))
        backend.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
        backend.decoder = decoders.ByteLevel()
        trainer = trainers.BpeTrainer(vocab_size=vocab_size, min_frequency=min_frequency,
            special_tokens=SPECIAL_TOKENS, initial_alphabet=pre_tokenizers.ByteLevel.alphabet(), show_progress=True)
        backend.train(paths, trainer)
        return cls(backend)

    @classmethod
    def from_file(cls, path: str | Path): return cls(Tokenizer.from_file(str(path)))

    def save(self, path: str | Path):
        target = Path(path); target.parent.mkdir(parents=True, exist_ok=True)
        self.backend.save(str(target), pretty=True)

    def encode(self, text: str, add_bos: bool = False, add_eos: bool = False) -> list[int]:
        ids = self.backend.encode(str(text)).ids
        if add_bos: ids.insert(0, self.bos_token_id)
        if add_eos: ids.append(self.eos_token_id)
        return ids

    def decode(self, ids: list[int]) -> str:
        return self.backend.decode([int(i) for i in ids], skip_special_tokens=True)

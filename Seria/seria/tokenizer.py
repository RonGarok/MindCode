"""UTF-8 byte tokenizer. IDs 0..255 are bytes, 256=BOS, 257=EOS."""
BOS = 256
EOS = 257
VOCAB_SIZE = 258

class ByteTokenizer:
    vocab_size = VOCAB_SIZE

    def encode(self, text: str, add_bos: bool = False, add_eos: bool = False) -> list[int]:
        ids = list(text.encode("utf-8", errors="replace"))
        if add_bos:
            ids.insert(0, BOS)
        if add_eos:
            ids.append(EOS)
        return ids

    def decode(self, ids: list[int]) -> str:
        data = bytes(i for i in ids if 0 <= int(i) <= 255)
        return data.decode("utf-8", errors="replace")

import tempfile
import unittest
from pathlib import Path

import torch

from seria.model import SeriaConfig, SeriaModel
from seria.data import normalize_instruction, TextTokenDataset


class DummyEncoding:
    def __init__(self, ids):
        self.ids = ids


class DummyTokenizer:
    def to_str(self):
        return '{"type":"dummy-tokenizer-v1"}'

    def encode(self, text):
        return DummyEncoding([1 + (ord(char) % 250) for char in text])


class SeriaV03Tests(unittest.TestCase):
    def test_target_architecture_dimensions(self):
        cfg = SeriaConfig()
        self.assertEqual(cfg.vocab_size, 16384)
        self.assertEqual(cfg.max_seq_len, 2048)
        self.assertEqual(cfg.d_model, 768)
        self.assertEqual(cfg.n_layers, 12)
        self.assertEqual(cfg.n_heads, 12)
        self.assertEqual(cfg.d_ff, 2048)

    def test_small_model_forward_and_backward(self):
        cfg = SeriaConfig(
            vocab_size=128, max_seq_len=32, d_model=64,
            n_layers=2, n_heads=4, d_ff=128,
        )
        model = SeriaModel(cfg)
        inputs = torch.randint(0, 128, (2, 16))
        targets = torch.randint(0, 128, (2, 16))
        logits, loss = model(inputs, targets)
        self.assertEqual(tuple(logits.shape), (2, 16, 128))
        self.assertTrue(torch.isfinite(loss))
        loss.backward()

    def test_embeddings_are_tied(self):
        cfg = SeriaConfig(
            vocab_size=128, max_seq_len=32, d_model=64,
            n_layers=1, n_heads=4, d_ff=128,
        )
        model = SeriaModel(cfg)
        self.assertIs(model.token_embedding.weight, model.lm_head.weight)

    def test_instruction_normalization(self):
        self.assertEqual(
            normalize_instruction({"instruction": "Question", "response": "Réponse"}),
            ("Question", "Réponse"),
        )

    def test_rejects_invalid_attention_dimensions(self):
        cfg = SeriaConfig(
            vocab_size=128, max_seq_len=32, d_model=60,
            n_layers=1, n_heads=8, d_ff=128,
        )
        with self.assertRaises(ValueError):
            SeriaModel(cfg)

    def test_memmap_token_dataset_and_shifted_targets(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            text_path = root / "train.txt"
            text_path.write_text("abcdefghijklmno\npqrstuvwxyz0123456789\n", encoding="utf-8")
            dataset = TextTokenDataset(
                text_path, DummyTokenizer(), seq_len=8, cache_dir=root / "cache"
            )
            self.assertGreaterEqual(len(dataset), 1)
            x, y = dataset[0]
            self.assertEqual(tuple(x.shape), (8,))
            self.assertEqual(tuple(y.shape), (8,))
            self.assertTrue(torch.equal(x[1:], y[:-1]))
            self.assertTrue(list((root / "cache").glob("*.u16")))


if __name__ == "__main__":
    unittest.main()

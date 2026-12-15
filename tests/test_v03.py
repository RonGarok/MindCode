import unittest

import torch

from seria.model import SeriaConfig, SeriaModel
from seria.data import normalize_instruction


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


if __name__ == "__main__":
    unittest.main()

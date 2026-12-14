import unittest
import torch
from seria.model import SeriaConfig, SeriaModel, apply_rope
from seria.data import normalize_instruction


class ModelTests(unittest.TestCase):
    def test_forward_and_loss(self):
        cfg=SeriaConfig(vocab_size=128,max_seq_len=32,d_model=64,n_layers=2,n_heads=4,d_ff=128)
        model=SeriaModel(cfg)
        x=torch.randint(0,128,(2,16)); y=torch.randint(0,128,(2,16))
        logits,loss=model(x,y)
        self.assertEqual(tuple(logits.shape),(2,16,128))
        self.assertTrue(torch.isfinite(loss))
        loss.backward()

    def test_tied_embeddings(self):
        cfg=SeriaConfig(vocab_size=128,max_seq_len=32,d_model=64,n_layers=1,n_heads=4,d_ff=128)
        model=SeriaModel(cfg)
        self.assertIs(model.token_embedding.weight,model.lm_head.weight)

    def test_instruction_normalization(self):
        self.assertEqual(normalize_instruction({"question":"Q","answer":"A"}),("Q","A"))


if __name__=="__main__": unittest.main()

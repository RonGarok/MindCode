import json
import random
import tempfile
import unittest
from pathlib import Path
import torch
from seria.v02.model import ModelConfig, SeriaV02
from seria.v02.tokenizer import SeriaBPETokenizer
from seria.v02.data import load_instruction_jsonl, make_instruction_batch
from seria.v02.inference import SeriaV02Runner
from seria.v02.research import SeriaResearchAssistant
from seria.v02.train import evaluate_instruction_loss, sample_pretraining_batch

class V02Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name)
        self.corpus=self.root/"corpus.txt"
        self.corpus.write_text(("La programmation informatique utilise des algorithmes. Python permet de manipuler des données. Linux est un système. " * 100),encoding="utf-8")
        self.tok=SeriaBPETokenizer.train([self.corpus],vocab_size=512,min_frequency=2)
    def tearDown(self): self.tmp.cleanup()
    def test_utf8_round_trip(self):
        text="Électronique, réseau et programmation : été déjà."
        self.assertEqual(self.tok.decode(self.tok.encode(text)),text)
        self.assertEqual(len({self.tok.pad_token_id,self.tok.bos_token_id,self.tok.eos_token_id}),3)
    def test_save_load(self):
        path=self.root/"tokenizer.json"; self.tok.save(path)
        loaded=SeriaBPETokenizer.from_file(path)
        self.assertEqual(loaded.encode("Bonjour été"),self.tok.encode("Bonjour été"))
    def test_instruction_batch_has_completion_labels(self):
        path=self.root/"train.jsonl"
        rows=[{"messages":[{"role":"user","content":"Question ?"},{"role":"assistant","content":"Réponse correcte."}]},
              {"prompt":"Question longue ?","completion":"Une deuxième réponse."}]
        path.write_text("\n".join(json.dumps(x,ensure_ascii=False) for x in rows),encoding="utf-8")
        examples=load_instruction_jsonl(path,self.tok)
        x,y=make_instruction_batch(examples,2,64,self.tok.pad_token_id,rng=random.Random(3))
        self.assertEqual(tuple(x.shape),tuple(y.shape)); self.assertEqual(x.size(0),2); self.assertLessEqual(x.size(1),64)
        self.assertTrue(torch.any(y!=-100))
    def test_short_completion_is_supervised_from_first_to_last_token(self):
        prompt=self.tok.encode("### USER\nQuestion ?\n### ASSISTANT\n",add_bos=True)
        completion=self.tok.encode("Réponse complète.",add_eos=True)
        _,labels=make_instruction_batch(
            [(prompt,completion)],1,128,self.tok.pad_token_id,rng=random.Random(7)
        )
        supervised=[int(token) for token in labels[0].tolist() if int(token)!=-100]
        self.assertEqual(supervised,completion)
    def test_kv_cache_matches_full_context_logits(self):
        cfg=ModelConfig(vocab_size=self.tok.vocab_size,d_model=32,n_heads=4,n_layers=2,d_ff=64,max_seq_len=64,
            bos_token_id=self.tok.bos_token_id,eos_token_id=self.tok.eos_token_id,pad_token_id=self.tok.pad_token_id)
        model=SeriaV02(cfg).eval()
        ids=torch.tensor([[self.tok.bos_token_id,*self.tok.encode("Bonjour, comment vas-tu ?")]],dtype=torch.long)
        full,_=model(ids)
        _,_,cache=model(ids[:,:-1],use_cache=True)
        cached_logits,_,_=model(ids[:,-1:],past_key_values=cache,use_cache=True)
        self.assertTrue(torch.allclose(full[:,-1,:],cached_logits[:,-1,:],atol=1e-5,rtol=1e-4))
    def test_instruction_batch_trims_padding(self):
        short_prompt=self.tok.encode("Q ?",add_bos=True)
        short_answer=self.tok.encode("Oui.",add_eos=True)
        long_prompt=self.tok.encode("### SYSTEM\nTu es un assistant clair.\n### USER\nExplique le fonctionnement du réseau informatique.\n### ASSISTANT\n",add_bos=True)
        long_answer=self.tok.encode("Un réseau relie plusieurs appareils.",add_eos=True)
        x,y=make_instruction_batch([(short_prompt,short_answer),(long_prompt,long_answer)],2,64,self.tok.pad_token_id,rng=random.Random(1))
        self.assertLess(x.size(1),64)
        self.assertEqual(tuple(x.shape),tuple(y.shape))
    def test_pretraining_batch_sampling_is_vectorized_and_shifted(self):
        tokens=torch.arange(80,dtype=torch.long)
        gen_a=torch.Generator().manual_seed(123)
        gen_b=torch.Generator().manual_seed(123)
        x,y=sample_pretraining_batch(tokens,4,12,gen_a)
        x2,y2=sample_pretraining_batch(tokens,4,12,gen_b)
        self.assertEqual(tuple(x.shape),(4,12))
        self.assertTrue(torch.equal(y[:,:-1],x[:,1:]))
        self.assertTrue(torch.equal(x,x2))
        self.assertTrue(torch.equal(y,y2))

    def test_instruction_validation_is_deterministic_for_long_answers(self):
        cfg=ModelConfig(vocab_size=self.tok.vocab_size,d_model=32,n_heads=4,n_layers=2,d_ff=64,max_seq_len=32,
            bos_token_id=self.tok.bos_token_id,eos_token_id=self.tok.eos_token_id,pad_token_id=self.tok.pad_token_id)
        model=SeriaV02(cfg)
        prompt=self.tok.encode("### USER\\nQuestion ?\\n### ASSISTANT\\n",add_bos=True)
        completion=self.tok.encode("Une réponse suffisamment longue pour dépasser la fenêtre de contexte. "*8,add_eos=True)
        examples=[(prompt,completion)]*4
        first=evaluate_instruction_loss(model,examples,2,32,self.tok.pad_token_id,"cpu")
        second=evaluate_instruction_loss(model,examples,2,32,self.tok.pad_token_id,"cpu")
        self.assertAlmostEqual(first,second,places=7)

    def test_model_forward_and_generate(self):
        cfg=ModelConfig(vocab_size=self.tok.vocab_size,d_model=32,n_heads=4,n_layers=2,d_ff=64,max_seq_len=64,
            bos_token_id=self.tok.bos_token_id,eos_token_id=self.tok.eos_token_id,pad_token_id=self.tok.pad_token_id)
        model=SeriaV02(cfg); ids=torch.tensor([[self.tok.bos_token_id,*self.tok.encode("Salut")]])
        logits,loss=model(ids,ids)
        self.assertEqual(tuple(logits.shape),(1,ids.size(1),cfg.vocab_size)); self.assertTrue(torch.isfinite(loss))
        self.assertGreaterEqual(model.generate(ids,max_new_tokens=2,temperature=0.05).size(1),ids.size(1))
    def test_checkpoint_runner_round_trip(self):
        cfg=ModelConfig(vocab_size=self.tok.vocab_size,d_model=32,n_heads=4,n_layers=2,d_ff=64,max_seq_len=64,
            bos_token_id=self.tok.bos_token_id,eos_token_id=self.tok.eos_token_id,pad_token_id=self.tok.pad_token_id)
        model=SeriaV02(cfg); tokenizer_path=self.root/"tokenizer.json"; self.tok.save(tokenizer_path)
        checkpoint=self.root/"model.pt"
        torch.save({"format_version":2,"config":cfg.to_dict(),"model":model.state_dict(),"tokenizer":str(tokenizer_path)},checkpoint)
        runner=SeriaV02Runner.from_checkpoint(checkpoint,device="cpu")
        self.assertIsInstance(runner.generate("Bonjour",max_new_tokens=2),str)
    def test_research_assistant_passes_sources_and_returns_provenance(self):
        class FakeRunner:
            def generate(self,prompt,**kwargs): self.prompt=prompt; return "Réponse test."
        class FakeStore:
            def search(self,question,limit=4): return [{"title":"Doc","url":"https://docs.example/test","content":"Extrait documentaire.","confidence":0.9}]
        runner=FakeRunner(); assistant=SeriaResearchAssistant(runner,FakeStore())
        result=assistant.ask("Question de recherche ?",web_search=False)
        self.assertEqual(result["answer"],"Réponse test.")
        self.assertEqual(result["sources"][0]["url"],"https://docs.example/test")
        self.assertIn("https://docs.example/test",runner.prompt)
    def test_research_assistant_includes_previous_turns(self):
        class FakeRunner:
            def generate(self,prompt,**kwargs):
                self.prompt=prompt
                return "Réponse avec contexte."
        class EmptyStore:
            def search(self,question,limit=4): return []
        runner=FakeRunner()
        assistant=SeriaResearchAssistant(runner,EmptyStore())
        assistant.ask(
            "Et toi ?",
            web_search=False,
            history=[("user","Comment vas-tu ?"),("assistant","Je vais bien.")],
        )
        self.assertIn("### USER\nComment vas-tu ?",runner.prompt)
        self.assertIn("### ASSISTANT\nJe vais bien.",runner.prompt)
        self.assertTrue(runner.prompt.endswith("### USER\nEt toi ?\n### ASSISTANT\n"))
    def test_invalid_config(self):
        with self.assertRaises(ValueError): ModelConfig(d_model=30,n_heads=4).validate()

if __name__=="__main__": unittest.main()

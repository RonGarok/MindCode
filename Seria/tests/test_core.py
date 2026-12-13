import unittest
from seria.tokenizer import ByteTokenizer, BOS, EOS, VOCAB_SIZE
from seria.agents import route_agent, build_prompt

class TokenizerTests(unittest.TestCase):
    def test_utf8_round_trip(self):
        tokenizer = ByteTokenizer()
        text = "Bonjour, Seria ! é 🚀"
        self.assertEqual(tokenizer.decode(tokenizer.encode(text)), text)

    def test_special_tokens(self):
        tokenizer = ByteTokenizer()
        ids = tokenizer.encode("abc", add_bos=True, add_eos=True)
        self.assertEqual(ids[0], BOS)
        self.assertEqual(ids[-1], EOS)
        self.assertEqual(tokenizer.vocab_size, VOCAB_SIZE)

class AgentTests(unittest.TestCase):
    def test_debug_routing(self):
        self.assertEqual(route_agent("J'ai une erreur traceback").agent, "debug")

    def test_skill_routing(self):
        self.assertEqual(route_agent("Crée un skill pour Rust").agent, "skill")

    def test_prompt_has_sections(self):
        prompt, agent = build_prompt("Écris une fonction Python.")
        self.assertIn("### SYSTEM", prompt)
        self.assertIn("### USER", prompt)
        self.assertEqual(agent, "code")

if __name__ == "__main__":
    unittest.main()

import tempfile
import unittest
from pathlib import Path
from seria.memory import MemoryStore

class MemoryStoreTests(unittest.TestCase):
    def test_isolates_users_and_keeps_recent_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = MemoryStore(str(Path(tmp) / "memory.sqlite"))
            store.save(1, "question 1", "answer 1")
            store.save(2, "private question", "private answer")
            for n in range(2, 24):
                store.save(1, f"question {n}", f"answer {n}")

            context = store.recent_context(1, limit=10)
            self.assertNotIn("private question", context)
            self.assertIn("question 23", context)
            self.assertNotIn("Utilisateur: question 1\n", context)

            other = store.recent_context(2)
            self.assertIn("private question", other)
            self.assertNotIn("question 23", other)

if __name__ == "__main__":
    unittest.main()

import tempfile
import unittest
from pathlib import Path

from seria.knowledge import KnowledgeStore, source_score, _extract


class KnowledgeTests(unittest.TestCase):
    def test_authoritative_sources_score_higher(self):
        self.assertGreater(source_score("https://docs.python.org/3/library/sqlite3.html"), 0.85)
        self.assertLess(source_score("https://random-blog.example/article"), 0.6)

    def test_html_extraction_removes_script_content(self):
        title, text = _extract(
            b"<html><title>Python docs</title><body><h1>SQLite</h1><p>Useful documentation text.</p><script>secret()</script></body></html>",
            "text/html",
        )
        self.assertEqual(title, "Python docs")
        self.assertIn("Useful documentation text.", text)
        self.assertNotIn("secret()", text)

    def test_shared_knowledge_can_be_retrieved(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = KnowledgeStore(str(Path(tmp) / "knowledge.sqlite"))
            content = (
                "Python SQLite documentation explains how applications connect to databases. "
                "The sqlite3 module provides a DB-API interface for creating connections, "
                "executing SQL statements, committing transactions and closing database handles. "
                "Applications should use parameterized queries to avoid SQL injection."
            )
            self.assertTrue(store.add_document(
                "https://docs.python.org/3/library/sqlite3.html",
                "Python sqlite3 documentation", content, 0.90
            ))
            results = store.search("Python SQLite database connection", limit=2)
            self.assertTrue(results)
            self.assertIn("sqlite3", results[0]["content"])
            self.assertEqual(store.count(), 1)


if __name__ == "__main__":
    unittest.main()

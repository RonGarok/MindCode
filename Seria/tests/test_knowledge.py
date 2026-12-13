import tempfile
import unittest
from pathlib import Path

from seria.knowledge import KnowledgeStore, KnowledgeEngine, source_score, _extract


class FakeResearcher:
    def __init__(self, pages):
        self.pages = pages

    def search(self, query, limit=4):
        return [{"url": page["url"], "title": page["title"], "snippet": ""} for page in self.pages[:limit]]

    def fetch(self, url):
        return next((page for page in self.pages if page["url"] == url), None)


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

    def test_auto_learning_requires_trusted_or_independent_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = KnowledgeStore(str(Path(tmp) / "knowledge.sqlite"))
            content = (
                "Python SQLite documentation describes database connections and SQL execution. "
                "The Python sqlite3 module supports transactions, parameterized queries, cursors "
                "and safe database access for applications."
            )
            one_blog = FakeResearcher([{
                "url": "https://random-blog.example/python-sqlite",
                "title": "Python SQLite documentation",
                "content": content,
                "confidence": 0.48,
            }])
            rejected = KnowledgeEngine(store, one_blog).research_and_learn("Python SQLite documentation")
            self.assertEqual(rejected["learned"], 0)

            official = FakeResearcher([{
                "url": "https://docs.python.org/3/library/sqlite3.html",
                "title": "Python SQLite documentation",
                "content": content,
                "confidence": 0.90,
            }])
            accepted = KnowledgeEngine(store, official).research_and_learn("Python SQLite documentation")
            self.assertEqual(accepted["learned"], 1)
            self.assertEqual(store.count(), 1)


if __name__ == "__main__":
    unittest.main()

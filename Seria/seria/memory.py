"""Opt-in per-user memory. Nothing is stored unless the request explicitly opts in."""
import sqlite3
from contextlib import closing
from pathlib import Path

class MemoryStore:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    user_text TEXT NOT NULL,
                    assistant_text TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
            """)
            db.execute("CREATE INDEX IF NOT EXISTS idx_turns_user ON turns(user_id, id DESC)")

    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("PRAGMA journal_mode=WAL")
        return db

    def recent_context(self, user_id: int, limit: int = 4) -> str:
        with closing(self._connect()) as db, db:
            rows = db.execute(
                "SELECT user_text, assistant_text FROM turns WHERE user_id=? ORDER BY id DESC LIMIT ?",
                (user_id, max(1, min(limit, 10)))
            ).fetchall()
        rows.reverse()
        return "\n".join(f"Utilisateur: {u}\nSeria: {a}" for u, a in rows)

    def save(self, user_id: int, user_text: str, assistant_text: str) -> None:
        with closing(self._connect()) as db, db:
            db.execute(
                "INSERT INTO turns(user_id,user_text,assistant_text) VALUES(?,?,?)",
                (user_id, user_text[:4000], assistant_text[:4000])
            )
            db.execute(
                "DELETE FROM turns WHERE user_id=? AND id NOT IN "
                "(SELECT id FROM turns WHERE user_id=? ORDER BY id DESC LIMIT 20)",
                (user_id, user_id)
            )

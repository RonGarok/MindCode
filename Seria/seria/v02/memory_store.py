"""SQLite conversation history and explicit user memory actions."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class SeriaMemoryStore:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path).expanduser()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    title TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_conversations_user
                    ON conversations(user_id, updated_at DESC);
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
                    role TEXT NOT NULL CHECK(role IN ('user','assistant')),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_messages_conversation
                    ON messages(conversation_id, id);
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_memories_user
                    ON memories(user_id, id DESC);
                """
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(str(self.path), timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    @staticmethod
    def _user(user_id: Any) -> str:
        value = str(user_id or "").strip()
        if not value or len(value) > 128:
            raise ValueError("A valid user_id (1-128 characters) is required")
        return value

    def append_message(self, conversation_id: str, user_id: str, role: str, content: str) -> None:
        user = self._user(user_id)
        if role not in ("user", "assistant"):
            raise ValueError("role must be user or assistant")
        text = str(content).strip()
        if not text or len(text) > 20000:
            raise ValueError("message must contain 1-20000 characters")
        now = _now()
        with self._connect() as db:
            db.execute(
                """INSERT INTO conversations(id,user_id,title,created_at,updated_at)
                   VALUES(?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at""",
                (conversation_id, user, text[:100] if role == "user" else "", now, now),
            )
            owner = db.execute(
                "SELECT user_id FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone()
            if owner is None or owner["user_id"] != user:
                raise PermissionError("Conversation does not belong to this user")
            db.execute(
                "INSERT INTO messages(conversation_id,role,content,created_at) VALUES(?,?,?,?)",
                (conversation_id, role, text, now),
            )

    def history(self, conversation_id: str, user_id: str, limit: int = 12) -> list[dict[str, str]]:
        user = self._user(user_id)
        limit = max(1, min(int(limit), 40))
        with self._connect() as db:
            owner = db.execute(
                "SELECT user_id FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone()
            if owner is None:
                return []
            if owner["user_id"] != user:
                raise PermissionError("Conversation does not belong to this user")
            rows = db.execute(
                """SELECT role,content FROM messages
                   WHERE conversation_id=? ORDER BY id DESC LIMIT ?""",
                (conversation_id, limit),
            ).fetchall()
        return [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]

    def list_conversations(self, user_id: str, limit: int = 30) -> list[dict[str, Any]]:
        user = self._user(user_id)
        limit = max(1, min(int(limit), 100))
        with self._connect() as db:
            rows = db.execute(
                """SELECT c.id,c.title,c.created_at,c.updated_at,
                          (SELECT COUNT(*) FROM messages m WHERE m.conversation_id=c.id) AS message_count
                   FROM conversations c WHERE c.user_id=?
                   ORDER BY c.updated_at DESC LIMIT ?""",
                (user, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def clear_history(self, conversation_id: str, user_id: str) -> bool:
        user = self._user(user_id)
        with self._connect() as db:
            row = db.execute(
                "SELECT user_id FROM conversations WHERE id=?", (conversation_id,)
            ).fetchone()
            if row is None:
                return False
            if row["user_id"] != user:
                raise PermissionError("Conversation does not belong to this user")
            db.execute("DELETE FROM conversations WHERE id=?", (conversation_id,))
        return True

    def save_memory(self, user_id: str, content: str, category: str = "general") -> int:
        user = self._user(user_id)
        text = str(content).strip()
        category = str(category or "general").strip()[:40]
        if not text or len(text) > 4000:
            raise ValueError("memory content must contain 1-4000 characters")
        with self._connect() as db:
            cur = db.execute(
                "INSERT INTO memories(user_id,category,content,created_at) VALUES(?,?,?,?)",
                (user, category or "general", text, _now()),
            )
            return int(cur.lastrowid)

    def search_memories(self, user_id: str, query: str = "", limit: int = 5) -> list[dict[str, Any]]:
        user = self._user(user_id)
        limit = max(1, min(int(limit), 20))
        terms = [term for term in str(query).lower().split() if len(term) > 2][:6]
        sql = "SELECT id,category,content,created_at FROM memories WHERE user_id=?"
        args: list[Any] = [user]
        if terms:
            sql += " AND (" + " OR ".join("lower(content) LIKE ?" for _ in terms) + ")"
            args.extend("%" + term.replace("%", "\\%").replace("_", "\\_") + "%" for term in terms)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        with self._connect() as db:
            rows = db.execute(sql, args).fetchall()
        return [dict(row) for row in rows]

    def list_memories(self, user_id: str, limit: int = 50) -> list[dict[str, Any]]:
        return self.search_memories(user_id, "", limit)

    def delete_memory(self, user_id: str, memory_id: int) -> bool:
        user = self._user(user_id)
        with self._connect() as db:
            cur = db.execute(
                "DELETE FROM memories WHERE id=? AND user_id=?", (int(memory_id), user)
            )
            return cur.rowcount > 0

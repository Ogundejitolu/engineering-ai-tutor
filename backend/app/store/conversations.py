"""SQLite conversation store behind a small interface (Supabase/Postgres implementation to follow)."""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConversationStore:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys=ON")
        self._lock = threading.Lock()
        with self._lock, self._db:
            self._db.executescript("""
            CREATE TABLE IF NOT EXISTS conversations(
              id TEXT PRIMARY KEY, title TEXT NOT NULL, mode TEXT NOT NULL, created_at TEXT NOT NULL, updated_at TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(
              id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
              role TEXT NOT NULL, content TEXT NOT NULL, mode TEXT, tool_trace TEXT,
              input_tokens INTEGER DEFAULT 0, output_tokens INTEGER DEFAULT 0, created_at TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS idx_msg_conv ON messages(conversation_id, created_at);
            """)

    def create(self, title: str, mode: str) -> dict:
        cid, now = str(uuid.uuid4()), _now()
        with self._lock, self._db:
            self._db.execute("INSERT INTO conversations VALUES(?,?,?,?,?)", (cid, title, mode, now, now))
        return self.get(cid)  # type: ignore[return-value]

    def get(self, cid: str) -> dict | None:
        with self._lock:
            r = self._db.execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
        return dict(r) if r else None

    def list(self, limit: int = 50) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def delete(self, cid: str) -> bool:
        with self._lock, self._db:
            return self._db.execute("DELETE FROM conversations WHERE id=?", (cid,)).rowcount > 0

    def set_title_mode(self, cid: str, title: str | None = None, mode: str | None = None) -> None:
        with self._lock, self._db:
            if title is not None:
                self._db.execute("UPDATE conversations SET title=? WHERE id=?", (title, cid))
            if mode is not None:
                self._db.execute("UPDATE conversations SET mode=? WHERE id=?", (mode, cid))

    def add_message(self, cid: str, role: str, content: str, mode: str | None = None, tool_trace: list | None = None,
                    input_tokens: int = 0, output_tokens: int = 0) -> dict:
        mid, now = str(uuid.uuid4()), _now()
        with self._lock, self._db:
            self._db.execute("INSERT INTO messages VALUES(?,?,?,?,?,?,?,?,?)",
                             (mid, cid, role, content, mode, json.dumps(tool_trace) if tool_trace else None, input_tokens, output_tokens, now))
            self._db.execute("UPDATE conversations SET updated_at=? WHERE id=?", (now, cid))
        return {"id": mid, "role": role, "content": content, "mode": mode, "tool_trace": tool_trace or [],
                "input_tokens": input_tokens, "output_tokens": output_tokens, "created_at": now}

    def messages(self, cid: str) -> list[dict]:
        with self._lock:
            rows = self._db.execute("SELECT * FROM messages WHERE conversation_id=? ORDER BY created_at, rowid", (cid,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["tool_trace"] = json.loads(d["tool_trace"]) if d["tool_trace"] else []
            out.append(d)
        return out

    def delete_message(self, cid: str, mid: str) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM messages WHERE id=? AND conversation_id=?", (mid, cid))

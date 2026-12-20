"""SQLite persistence: vehicle profile, chunk store, FTS5 keyword index, run history."""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.init_schema()

    @contextmanager
    def conn(self) -> Iterator[sqlite3.Connection]:
        c = sqlite3.connect(self.path, timeout=30)
        c.row_factory = sqlite3.Row
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def init_schema(self) -> None:
        with self.conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS vehicle_profile(id INTEGER PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS chunks(
                    chunk_id TEXT PRIMARY KEY, payload TEXT NOT NULL, subsystem TEXT, content_type TEXT,
                    printed_page TEXT, pdf_page INTEGER, source_document TEXT);
                CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
                    chunk_id UNINDEXED, text, heading, tokenize='porter unicode61');
                CREATE TABLE IF NOT EXISTS vehicle_context(id INTEGER PRIMARY KEY, payload TEXT NOT NULL, updated_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS ingestion_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT, status TEXT, summary TEXT);
                CREATE TABLE IF NOT EXISTS evaluation_runs(id INTEGER PRIMARY KEY AUTOINCREMENT, ran_at TEXT, summary TEXT, results TEXT);
                """
            )

    # ---------------- vehicle profile ----------------
    def save_profile(self, payload: dict[str, Any]) -> str:
        ts = now_iso()
        with self.conn() as c:
            c.execute("INSERT INTO vehicle_profile(id,payload,updated_at) VALUES(1,?,?) "
                      "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                      (json.dumps(payload), ts))
        return ts

    def load_profile(self) -> tuple[dict[str, Any], str] | None:
        with self.conn() as c:
            r = c.execute("SELECT payload, updated_at FROM vehicle_profile WHERE id=1").fetchone()
        return (json.loads(r["payload"]), r["updated_at"]) if r else None

    def save_context(self, payload: dict[str, Any]) -> None:
        with self.conn() as c:
            c.execute("INSERT INTO vehicle_context(id,payload,updated_at) VALUES(1,?,?) ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at",
                      (json.dumps(payload), now_iso()))

    def load_context(self) -> dict[str, Any] | None:
        with self.conn() as c:
            r = c.execute("SELECT payload FROM vehicle_context WHERE id=1").fetchone()
        return json.loads(r["payload"]) if r else None

    # ---------------- chunks + FTS ----------------
    def replace_chunks(self, chunks: list[dict[str, Any]]) -> None:
        with self.conn() as c:
            c.execute("DELETE FROM chunks"); c.execute("DELETE FROM chunks_fts")
            for ch in chunks:
                c.execute("INSERT INTO chunks VALUES(?,?,?,?,?,?,?)",
                          (ch["chunk_id"], json.dumps(ch), ch.get("subsystem"), ch.get("content_type"),
                           ch.get("printed_page"), ch.get("pdf_page"), ch.get("source_document")))
                c.execute("INSERT INTO chunks_fts(chunk_id,text,heading) VALUES(?,?,?)",
                          (ch["chunk_id"], ch["text"], ch.get("heading") or ""))

    def get_chunks(self, ids: list[str] | None = None) -> list[dict[str, Any]]:
        with self.conn() as c:
            if ids is None:
                rows = c.execute("SELECT payload FROM chunks ORDER BY pdf_page, rowid").fetchall()
            else:
                q = ",".join("?" * len(ids))
                rows = c.execute(f"SELECT payload FROM chunks WHERE chunk_id IN ({q})", ids).fetchall()
        return [json.loads(r["payload"]) for r in rows]

    def count_chunks(self) -> int:
        with self.conn() as c:
            return c.execute("SELECT COUNT(*) n FROM chunks").fetchone()["n"]

    def fts_search(self, match_query: str, limit: int) -> list[tuple[str, float]]:
        if not match_query.strip():
            return []
        with self.conn() as c:
            try:
                rows = c.execute(
                    "SELECT chunk_id, bm25(chunks_fts, 1.0, 0.5) AS s FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY s LIMIT ?",
                    (match_query, limit)).fetchall()
            except sqlite3.OperationalError:
                return []
        return [(r["chunk_id"], r["s"]) for r in rows]

    # ---------------- runs ----------------
    def log_ingestion(self, started: str, status: str, summary: dict[str, Any]) -> None:
        with self.conn() as c:
            c.execute("INSERT INTO ingestion_runs(started_at,finished_at,status,summary) VALUES(?,?,?,?)",
                      (started, now_iso(), status, json.dumps(summary)))

    def save_evaluation(self, summary: dict[str, Any], results: list[dict[str, Any]]) -> None:
        with self.conn() as c:
            c.execute("INSERT INTO evaluation_runs(ran_at,summary,results) VALUES(?,?,?)",
                      (now_iso(), json.dumps(summary), json.dumps(results)))

    def latest_evaluation(self) -> dict[str, Any] | None:
        with self.conn() as c:
            r = c.execute("SELECT ran_at, summary, results FROM evaluation_runs ORDER BY id DESC LIMIT 1").fetchone()
        return {"ran_at": r["ran_at"], "summary": json.loads(r["summary"]), "results": json.loads(r["results"])} if r else None

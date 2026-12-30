from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def hash_assumptions(data: Any) -> str:
    raw = json.dumps(data, sort_keys=True, ensure_ascii=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def hash_content(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class StorageBackend(ABC):
    """Abstract persistence interface for jobs, SSE event replay, and the Knowledge Index."""

    @abstractmethod
    def save_job(
        self,
        job_id: str,
        request_dict: dict,
        status: str,
        stage: str | None,
        error: str | None,
        report_dict: dict | None,
    ) -> None: ...

    @abstractmethod
    def get_job(self, job_id: str) -> dict | None: ...

    @abstractmethod
    def append_event(
        self, job_id: str, seq: int, status: str, stage: str, message: str, scope: str | None
    ) -> None: ...

    @abstractmethod
    def get_events(self, job_id: str) -> list[dict]: ...

    @abstractmethod
    def get_knowledge(
        self,
        repo: str,
        commit_sha: str,
        path: str,
        symbol: str,
        analysis_version: str,
        assumptions_hash: str,
    ) -> dict | None: ...

    @abstractmethod
    def put_knowledge(
        self,
        repo: str,
        commit_sha: str,
        path: str,
        symbol: str,
        analysis_version: str,
        assumptions_hash: str,
        content_hash: str,
        payload: dict,
        dependencies: list[tuple[str, str]],
    ) -> str: ...

    @abstractmethod
    def invalidate_path(self, repo: str, path: str, new_content_hash: str | None = None) -> int: ...

    @abstractmethod
    def index_file(
        self, repo: str, commit_sha: str, path: str, symbols: list[str], content: str
    ) -> None: ...

    @abstractmethod
    def search_files(
        self, query: str, repo: str | None = None, limit: int = 20
    ) -> tuple[list[dict], int, str]: ...


class SQLiteStorage(StorageBackend):
    """SQLite persistence for jobs, event streams, and revision-aware Knowledge Index."""

    def __init__(self, db_path: str = "data/evaloryx.db") -> None:
        self.db_path = db_path
        self._lock = threading.Lock()
        if db_path != ":memory:":
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, check_same_thread=False, timeout=30.0)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock, self._conn:
            self._conn.executescript(
                """
                PRAGMA journal_mode=WAL;
                PRAGMA busy_timeout=5000;
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    request_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT,
                    error TEXT,
                    report_json TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS job_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    job_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    stage TEXT NOT NULL,
                    message TEXT NOT NULL,
                    scope TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_job_events_job_seq
                    ON job_events(job_id, seq);

                CREATE TABLE IF NOT EXISTS knowledge_index (
                    cache_key TEXT PRIMARY KEY,
                    repo TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    path TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    analysis_version TEXT NOT NULL,
                    assumptions_hash TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_knowledge_repo_path
                    ON knowledge_index(repo, path);

                CREATE TABLE IF NOT EXISTS knowledge_deps (
                    dep_repo TEXT NOT NULL,
                    dep_path TEXT NOT NULL,
                    dependent_key TEXT NOT NULL,
                    PRIMARY KEY (dep_repo, dep_path, dependent_key)
                );

                CREATE TABLE IF NOT EXISTS indexed_files (
                    repo TEXT NOT NULL,
                    commit_sha TEXT NOT NULL,
                    path TEXT NOT NULL,
                    symbols_json TEXT NOT NULL,
                    content TEXT NOT NULL,
                    indexed_at TEXT NOT NULL,
                    PRIMARY KEY (repo, commit_sha, path)
                );
                """
            )
            self._has_fts5 = False
            try:
                self._conn.execute(
                    """
                    CREATE VIRTUAL TABLE IF NOT EXISTS file_fts USING fts5(
                        repo,
                        commit_sha UNINDEXED,
                        path,
                        symbols,
                        content
                    );
                    """
                )
                self._has_fts5 = True
            except sqlite3.OperationalError:
                self._has_fts5 = False

    @staticmethod
    def make_cache_key(
        repo: str,
        commit_sha: str,
        path: str,
        symbol: str,
        analysis_version: str,
        assumptions_hash: str,
    ) -> str:
        raw = "|".join([repo, commit_sha, path, symbol, analysis_version, assumptions_hash])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def save_job(
        self,
        job_id: str,
        request_dict: dict,
        status: str,
        stage: str | None,
        error: str | None,
        report_dict: dict | None,
    ) -> None:
        now = _utc_now()
        req_json = json.dumps(request_dict, ensure_ascii=True)
        rep_json = json.dumps(report_dict, ensure_ascii=True) if report_dict is not None else None
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO jobs (id, request_json, status, stage, error, report_json, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status=excluded.status,
                    stage=excluded.stage,
                    error=excluded.error,
                    report_json=COALESCE(excluded.report_json, jobs.report_json),
                    updated_at=excluded.updated_at
                """,
                (job_id, req_json, status, stage, error, rep_json, now, now),
            )

    def get_job(self, job_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "request": json.loads(row["request_json"]),
            "status": row["status"],
            "stage": row["stage"],
            "error": row["error"],
            "report": json.loads(row["report_json"]) if row["report_json"] else None,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def append_event(
        self, job_id: str, seq: int, status: str, stage: str, message: str, scope: str | None
    ) -> None:
        now = _utc_now()
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO job_events (job_id, seq, status, stage, message, scope, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (job_id, seq, status, stage, message, scope, now),
            )

    def get_events(self, job_id: str) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT seq, status, stage, message, scope FROM job_events WHERE job_id = ? ORDER BY seq ASC",
                (job_id,),
            ).fetchall()
        return [
            {
                "id": r["seq"],
                "status": r["status"],
                "stage": r["stage"],
                "message": r["message"],
                "scope": r["scope"],
            }
            for r in rows
        ]

    def get_knowledge(
        self,
        repo: str,
        commit_sha: str,
        path: str,
        symbol: str,
        analysis_version: str,
        assumptions_hash: str,
    ) -> dict | None:
        key = self.make_cache_key(repo, commit_sha, path, symbol, analysis_version, assumptions_hash)
        with self._lock:
            row = self._conn.execute(
                "SELECT payload_json, content_hash FROM knowledge_index WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if not row:
            return None
        return {
            "cache_key": key,
            "content_hash": row["content_hash"],
            "payload": json.loads(row["payload_json"]),
        }

    def put_knowledge(
        self,
        repo: str,
        commit_sha: str,
        path: str,
        symbol: str,
        analysis_version: str,
        assumptions_hash: str,
        content_hash: str,
        payload: dict,
        dependencies: list[tuple[str, str]],
    ) -> str:
        key = self.make_cache_key(repo, commit_sha, path, symbol, analysis_version, assumptions_hash)
        now = _utc_now()
        payload_json = json.dumps(payload, ensure_ascii=True)
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO knowledge_index (
                    cache_key, repo, commit_sha, path, symbol, analysis_version,
                    assumptions_hash, content_hash, payload_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    content_hash=excluded.content_hash,
                    payload_json=excluded.payload_json,
                    created_at=excluded.created_at
                """,
                (
                    key,
                    repo,
                    commit_sha,
                    path,
                    symbol,
                    analysis_version,
                    assumptions_hash,
                    content_hash,
                    payload_json,
                    now,
                ),
            )
            self._conn.execute("DELETE FROM knowledge_deps WHERE dependent_key = ?", (key,))
            for dep_repo, dep_path in dependencies:
                self._conn.execute(
                    """
                    INSERT OR IGNORE INTO knowledge_deps (dep_repo, dep_path, dependent_key)
                    VALUES (?, ?, ?)
                    """,
                    (dep_repo, dep_path, key),
                )
        return key

    def invalidate_path(self, repo: str, path: str, new_content_hash: str | None = None) -> int:
        """Invalidate cached entries for (repo, path) and any callers depending on it."""
        with self._lock, self._conn:
            if new_content_hash is not None:
                existing = self._conn.execute(
                    "SELECT cache_key, content_hash FROM knowledge_index WHERE repo = ? AND path = ?",
                    (repo, path),
                ).fetchall()
                if existing and all(r["content_hash"] == new_content_hash for r in existing):
                    return 0

            dep_rows = self._conn.execute(
                "SELECT dependent_key FROM knowledge_deps WHERE dep_repo = ? AND dep_path = ?",
                (repo, path),
            ).fetchall()
            dependent_keys = [r["dependent_key"] for r in dep_rows]

            cur1 = self._conn.execute(
                "DELETE FROM knowledge_index WHERE repo = ? AND path = ?",
                (repo, path),
            )
            deleted = cur1.rowcount
            for dkey in dependent_keys:
                cur2 = self._conn.execute(
                    "DELETE FROM knowledge_index WHERE cache_key = ?",
                    (dkey,),
                )
                deleted += cur2.rowcount
                self._conn.execute("DELETE FROM knowledge_deps WHERE dependent_key = ?", (dkey,))
            self._conn.execute(
                "DELETE FROM knowledge_deps WHERE dep_repo = ? AND dep_path = ?",
                (repo, path),
            )
            return deleted

    def index_file(
        self, repo: str, commit_sha: str, path: str, symbols: list[str], content: str
    ) -> None:
        """Persist a fetched file's text and parsed symbol names for fast offline word search."""
        if not content:
            return
        now = _utc_now()
        clean_syms = list(dict.fromkeys(s for s in symbols if s))[:120]
        sym_json = json.dumps(clean_syms, ensure_ascii=True)
        sym_text = " ".join(clean_syms)
        clipped = content[:200_000]
        with self._lock, self._conn:
            self._conn.execute(
                """
                INSERT INTO indexed_files (repo, commit_sha, path, symbols_json, content, indexed_at)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo, commit_sha, path) DO UPDATE SET
                    symbols_json=excluded.symbols_json,
                    content=excluded.content,
                    indexed_at=excluded.indexed_at
                """,
                (repo, commit_sha, path, sym_json, clipped, now),
            )
            if self._has_fts5:
                self._conn.execute(
                    "DELETE FROM file_fts WHERE repo = ? AND commit_sha = ? AND path = ?",
                    (repo, commit_sha, path),
                )
                self._conn.execute(
                    "INSERT INTO file_fts (repo, commit_sha, path, symbols, content) VALUES (?, ?, ?, ?, ?)",
                    (repo, commit_sha, path, sym_text, clipped),
                )

    @staticmethod
    def _extract_hit_line(content: str, needle_terms: list[str]) -> tuple[int, str]:
        lines = content.splitlines()
        if not lines:
            return 1, ""
        lowered_terms = [t.lower() for t in needle_terms if t]
        for idx, line in enumerate(lines, 1):
            llow = line.lower()
            if any(t in llow for t in lowered_terms):
                return idx, line.strip()[:220]
        return 1, lines[0].strip()[:220]

    def search_files(
        self, query: str, repo: str | None = None, limit: int = 20
    ) -> tuple[list[dict], int, str]:
        """Search every indexed word/symbol offline via SQLite FTS5 (or LIKE fallback)."""
        import re

        safe_limit = max(1, min(limit, 50))
        terms = [t for t in re.findall(r"[A-Za-z0-9_]+", query) if len(t) >= 2][:6]
        with self._lock:
            total = int(
                self._conn.execute("SELECT COUNT(*) FROM indexed_files").fetchone()[0]
            )
            if not terms:
                return [], total, ("sqlite_fts5" if self._has_fts5 else "sqlite_like_fallback")

            hits: list[dict] = []
            engine = "sqlite_fts5" if self._has_fts5 else "sqlite_like_fallback"

            if self._has_fts5:
                # Quote tokens for FTS5 safety so punctuation/keywords never raise syntax errors
                match_expr = " AND ".join(f'"{t}"*' for t in terms)
                if repo:
                    rows = self._conn.execute(
                        """
                        SELECT f.repo, f.commit_sha, f.path, i.symbols_json, i.content
                        FROM file_fts f
                        JOIN indexed_files i
                          ON i.repo = f.repo AND i.commit_sha = f.commit_sha AND i.path = f.path
                        WHERE file_fts MATCH ? AND lower(f.repo) = lower(?)
                        LIMIT ?
                        """,
                        (match_expr, repo.strip(), safe_limit),
                    ).fetchall()
                else:
                    rows = self._conn.execute(
                        """
                        SELECT f.repo, f.commit_sha, f.path, i.symbols_json, i.content
                        FROM file_fts f
                        JOIN indexed_files i
                          ON i.repo = f.repo AND i.commit_sha = f.commit_sha AND i.path = f.path
                        WHERE file_fts MATCH ?
                        LIMIT ?
                        """,
                        (match_expr, safe_limit),
                    ).fetchall()
            else:
                pattern = f"%{terms[0]}%"
                if repo:
                    rows = self._conn.execute(
                        """
                        SELECT repo, commit_sha, path, symbols_json, content
                        FROM indexed_files
                        WHERE (lower(content) LIKE lower(?) OR lower(symbols_json) LIKE lower(?) OR lower(path) LIKE lower(?))
                          AND lower(repo) = lower(?)
                        LIMIT ?
                        """,
                        (pattern, pattern, pattern, repo.strip(), safe_limit),
                    ).fetchall()
                else:
                    rows = self._conn.execute(
                        """
                        SELECT repo, commit_sha, path, symbols_json, content
                        FROM indexed_files
                        WHERE lower(content) LIKE lower(?) OR lower(symbols_json) LIKE lower(?) OR lower(path) LIKE lower(?)
                        LIMIT ?
                        """,
                        (pattern, pattern, pattern, safe_limit),
                    ).fetchall()

            for r in rows:
                line_no, snippet = self._extract_hit_line(r["content"], terms)
                hits.append(
                    {
                        "repo": r["repo"],
                        "commit_sha": r["commit_sha"],
                        "path": r["path"],
                        "symbols": json.loads(r["symbols_json"]),
                        "line_number": line_no,
                        "snippet": snippet,
                    }
                )
            return hits, total, engine

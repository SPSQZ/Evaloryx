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
                """
            )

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

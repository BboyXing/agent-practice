from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

from .gateway import GatewayTraceEvent


class TraceStore:
    """把每次 Gateway attempt 追加写入 SQLite。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS gateway_traces (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trace_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    route TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    error_code TEXT,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    total_tokens INTEGER,
                    cached_tokens INTEGER,
                    reasoning_tokens INTEGER,
                    ttft_ms REAL,
                    total_ms REAL,
                    finish_reason TEXT,
                    is_retry INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._conn.commit()

    def record(self, event: GatewayTraceEvent) -> None:
        usage = event.usage
        with self._lock:
            self._conn.execute(
                """
                INSERT INTO gateway_traces (
                    trace_id, tenant_id, route, provider, model, attempt,
                    status, error_code, prompt_tokens, completion_tokens,
                    total_tokens, cached_tokens, reasoning_tokens,
                    ttft_ms, total_ms, finish_reason, is_retry, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.trace_id,
                    event.tenant_id,
                    event.route,
                    event.provider,
                    event.model,
                    event.attempt,
                    event.status,
                    event.error_code,
                    usage.prompt_tokens if usage else None,
                    usage.completion_tokens if usage else None,
                    usage.total_tokens if usage else None,
                    usage.cached_tokens if usage else None,
                    usage.reasoning_tokens if usage else None,
                    event.ttft_ms,
                    event.total_ms,
                    event.finish_reason,
                    1 if event.is_retry else 0,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
            self._conn.commit()

    def list_traces(self, trace_id: str | None = None) -> list[dict]:
        with self._lock:
            if trace_id is None:
                rows = self._conn.execute(
                    "SELECT * FROM gateway_traces ORDER BY id"
                ).fetchall()
            else:
                rows = self._conn.execute(
                    "SELECT * FROM gateway_traces WHERE trace_id = ? ORDER BY id",
                    (trace_id,),
                ).fetchall()
        return [dict(row) for row in rows]

    def close(self) -> None:
        with self._lock:
            self._conn.close()

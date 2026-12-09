from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path

from .result import FinishReason, TokenUsage
from .run_events import RunEvent, RunEventType


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    CANCELLING = "cancelling"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


class RunStore:
    """SQLite 持久化 Run 状态与可重放事件。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    last_seq INTEGER NOT NULL DEFAULT 0,
                    error_code TEXT,
                    finish_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS run_events (
                    run_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    type TEXT NOT NULL,
                    text TEXT NOT NULL,
                    finish_reason TEXT,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    total_tokens INTEGER,
                    cached_tokens INTEGER,
                    reasoning_tokens INTEGER,
                    error_code TEXT,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (run_id, seq)
                );
                """
            )
            self._conn.commit()

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def create_run(self, run_id: str) -> None:
        now = self._now()
        with self._lock:
            self._conn.execute(
                "INSERT INTO runs(run_id, status, last_seq, created_at, updated_at) "
                "VALUES (?, ?, 0, ?, ?)",
                (run_id, RunStatus.QUEUED.value, now, now),
            )
            self._conn.commit()

    def get_run(self, run_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return dict(row) if row else None

    def set_status(
        self,
        run_id: str,
        status: RunStatus,
        *,
        error_code: str | None = None,
        finish_reason: str | None = None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                "UPDATE runs SET status = ?, error_code = COALESCE(?, error_code), "
                "finish_reason = COALESCE(?, finish_reason), updated_at = ? WHERE run_id = ?",
                (status.value, error_code, finish_reason, self._now(), run_id),
            )
            self._conn.commit()

    def append_event(
        self,
        run_id: str,
        event_type: RunEventType,
        *,
        text: str = "",
        finish_reason: FinishReason | None = None,
        usage: TokenUsage | None = None,
        error_code: str | None = None,
    ) -> RunEvent:
        now = self._now()
        with self._lock:
            run = self._conn.execute(
                "SELECT * FROM runs WHERE run_id = ?", (run_id,)
            ).fetchone()
            if run is None:
                raise KeyError(run_id)
            if run["status"] in {
                RunStatus.COMPLETED.value,
                RunStatus.CANCELLED.value,
                RunStatus.FAILED.value,
            }:
                raise ValueError("run already terminal")
            seq = int(run["last_seq"]) + 1
            self._conn.execute(
                """
                INSERT INTO run_events(
                    run_id, seq, type, text, finish_reason,
                    prompt_tokens, completion_tokens, total_tokens,
                    cached_tokens, reasoning_tokens, error_code, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    seq,
                    event_type.value,
                    text,
                    finish_reason.value if finish_reason else None,
                    usage.prompt_tokens if usage else None,
                    usage.completion_tokens if usage else None,
                    usage.total_tokens if usage else None,
                    usage.cached_tokens if usage else None,
                    usage.reasoning_tokens if usage else None,
                    error_code,
                    now,
                ),
            )
            next_status = run["status"]
            if event_type == RunEventType.DONE:
                next_status = RunStatus.COMPLETED.value
            elif event_type == RunEventType.ERROR:
                next_status = RunStatus.FAILED.value
            elif event_type == RunEventType.CANCELLED:
                next_status = RunStatus.CANCELLED.value
            self._conn.execute(
                "UPDATE runs SET last_seq = ?, status = ?, updated_at = ?, "
                "error_code = COALESCE(?, error_code), "
                "finish_reason = COALESCE(?, finish_reason) WHERE run_id = ?",
                (
                    seq,
                    next_status,
                    now,
                    error_code,
                    finish_reason.value if finish_reason else None,
                    run_id,
                ),
            )
            self._conn.commit()
        return RunEvent(
            run_id=run_id,
            seq=seq,
            type=event_type,
            text=text,
            finish_reason=finish_reason,
            usage=usage,
            error_code=error_code,
        )

    def list_after(self, run_id: str, after: int = 0) -> list[RunEvent]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM run_events WHERE run_id = ? AND seq > ? ORDER BY seq",
                (run_id, after),
            ).fetchall()
        events: list[RunEvent] = []
        for row in rows:
            usage = None
            if row["total_tokens"] is not None:
                usage = TokenUsage(
                    prompt_tokens=row["prompt_tokens"] or 0,
                    completion_tokens=row["completion_tokens"] or 0,
                    total_tokens=row["total_tokens"] or 0,
                    cached_tokens=row["cached_tokens"] or 0,
                    reasoning_tokens=row["reasoning_tokens"] or 0,
                )
            events.append(
                RunEvent(
                    run_id=row["run_id"],
                    seq=row["seq"],
                    type=RunEventType(row["type"]),
                    text=row["text"] or "",
                    finish_reason=(
                        FinishReason(row["finish_reason"]) if row["finish_reason"] else None
                    ),
                    usage=usage,
                    error_code=row["error_code"],
                )
            )
        return events

    def close(self) -> None:
        with self._lock:
            self._conn.close()

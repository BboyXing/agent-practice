from __future__ import annotations

from threading import Lock

from .result import FinishReason, TokenUsage
from .run_events import RunEvent, RunEventType


class EventStore:
    """进程内 append-only 事件存储；生产环境可替换成数据库/Redis Stream。"""

    def __init__(self) -> None:
        self._events: dict[str, list[RunEvent]] = {}
        self._lock = Lock()

    def append(
        self,
        run_id: str,
        event_type: RunEventType,
        *,
        text: str = "",
        finish_reason: FinishReason | None = None,
        usage: TokenUsage | None = None,
        error_code: str | None = None,
    ) -> RunEvent:
        with self._lock:
            events = self._events.setdefault(run_id, [])
            if events and events[-1].terminal:
                raise ValueError("run already has a terminal event")
            event = RunEvent(
                run_id=run_id,
                seq=len(events) + 1,
                type=event_type,
                text=text,
                finish_reason=finish_reason,
                usage=usage,
                error_code=error_code,
            )
            events.append(event)
            return event

    def list_after(self, run_id: str, last_event_id: int = 0) -> list[RunEvent]:
        """返回 seq > last_event_id 的事件；0 表示从头开始。"""
        with self._lock:
            return [event for event in self._events.get(run_id, []) if event.seq > last_event_id]

    def last_seq(self, run_id: str) -> int:
        with self._lock:
            events = self._events.get(run_id, [])
            return events[-1].seq if events else 0

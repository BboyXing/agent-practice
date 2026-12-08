from __future__ import annotations

import json

from .event_store import EventStore
from .run_events import RunEvent


def encode_sse(event: RunEvent) -> str:
    payload = json.dumps(event.as_dict(), ensure_ascii=False)
    return f"id: {event.seq}\ndata: {payload}\n\n"


def replay_sse(store: EventStore, run_id: str, last_event_id: int = 0):
    """把 seq > last_event_id 的事件编码成 SSE；0 表示从头开始。"""
    for event in store.list_after(run_id, last_event_id):
        yield encode_sse(event)

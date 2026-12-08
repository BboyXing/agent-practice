import pytest

from model_api import (
    EventStore,
    FinishReason,
    RunEventType,
    TokenUsage,
    encode_sse,
    replay_sse,
)
from model_api.sse import parse_sse


def test_event_store_assigns_monotonic_seq():
    store = EventStore()
    first = store.append("run_1", RunEventType.CHUNK, text="你")
    second = store.append("run_1", RunEventType.CHUNK, text="好")
    done = store.append(
        "run_1",
        RunEventType.DONE,
        finish_reason=FinishReason.STOP,
        usage=TokenUsage(prompt_tokens=1, completion_tokens=2, total_tokens=3),
    )
    assert [first.seq, second.seq, done.seq] == [1, 2, 3]
    assert done.terminal


def test_event_store_replays_after_last_event_id():
    store = EventStore()
    store.append("run_1", RunEventType.CHUNK, text="你")
    store.append("run_1", RunEventType.CHUNK, text="好")
    store.append("run_1", RunEventType.DONE, finish_reason=FinishReason.STOP)
    assert [event.seq for event in store.list_after("run_1", 2)] == [3]


def test_event_store_rejects_event_after_terminal():
    store = EventStore()
    store.append("run_1", RunEventType.DONE, finish_reason=FinishReason.STOP)
    with pytest.raises(ValueError, match="terminal"):
        store.append("run_1", RunEventType.CHUNK, text="迟到的内容")


def test_runs_are_isolated():
    store = EventStore()
    store.append("run_a", RunEventType.CHUNK, text="a")
    store.append("run_b", RunEventType.CHUNK, text="b")
    assert [event.text for event in store.list_after("run_a")] == ["a"]
    assert [event.text for event in store.list_after("run_b")] == ["b"]


def test_sse_encode_and_replay_roundtrip():
    store = EventStore()
    store.append("run_1", RunEventType.CHUNK, text="你")
    store.append("run_1", RunEventType.DONE, finish_reason=FinishReason.STOP)

    frames = list(replay_sse(store, "run_1", last_event_id=1))
    assert frames[0].startswith("id: 2\n")
    events = list(parse_sse(frames[0].splitlines()))
    assert events[0]["seq"] == 2
    assert events[0]["type"] == "done"


def test_encode_sse_has_id_and_data():
    store = EventStore()
    event = store.append("run_1", RunEventType.CHUNK, text="你")
    frame = encode_sse(event)
    assert frame.startswith("id: 1\n")
    assert "data: " in frame
    assert frame.endswith("\n\n")

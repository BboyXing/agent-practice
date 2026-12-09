import threading
import time

from fastapi.testclient import TestClient

from app import create_app
from model_api import (
    FinishReason,
    Gateway,
    MiniGateway,
    ModelStreamEvent,
    ProviderCapabilities,
    ProviderSpec,
    Route,
    RunManager,
    RunStatus,
    RunStore,
)


class GoodStreamProvider:
    def stream(self, messages, options):
        yield ModelStreamEvent(kind="chunk", text="A")
        yield ModelStreamEvent(kind="chunk", text="B")
        yield ModelStreamEvent(kind="done", finish_reason=FinishReason.STOP)


class SlowStreamProvider:
    def __init__(self):
        self.release = threading.Event()

    def stream(self, messages, options):
        yield ModelStreamEvent(kind="chunk", text="A")
        self.release.wait(timeout=2)
        yield ModelStreamEvent(kind="chunk", text="B")
        yield ModelStreamEvent(kind="done", finish_reason=FinishReason.STOP)


def make_manager(tmp_path, provider):
    spec = ProviderSpec(
        "fake",
        "fake-model",
        provider,
        ProviderCapabilities(supports_streaming=True),
    )
    gateway = Gateway({"default": Route("default", ("fake",))}, {"fake": spec})
    mini = MiniGateway(gateway)
    return mini, RunManager(mini, RunStore(tmp_path / "runs.db"))


def payload():
    return {"model": "default", "messages": [{"role": "user", "content": "hi"}]}


def test_run_without_subscriber_persists_and_replays(tmp_path):
    _, manager = make_manager(tmp_path, GoodStreamProvider())
    run_id = manager.create(payload())
    run = manager.wait_terminal(run_id)
    assert run["status"] == RunStatus.COMPLETED.value
    events = list(manager.events(run_id))
    assert [event.type.value for event in events] == ["chunk", "chunk", "done"]
    assert [event.seq for event in events] == [1, 2, 3]
    assert list(manager.events(run_id, after=1))[0].seq == 2
    assert manager.store.get_run(run_id)["last_seq"] == 3

    path = manager.store.path
    manager.store.close()
    reopened = RunStore(path)
    assert reopened.get_run(run_id)["status"] == RunStatus.COMPLETED.value
    assert [event.seq for event in reopened.list_after(run_id, 2)] == [3]
    reopened.close()


def test_cancel_stops_after_current_chunk(tmp_path):
    provider = SlowStreamProvider()
    _, manager = make_manager(tmp_path, provider)
    run_id = manager.create(payload())

    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        if manager.store.list_after(run_id):
            break
        time.sleep(0.01)
    assert manager.store.list_after(run_id)

    cancelled = manager.cancel(run_id)
    assert cancelled["status"] == RunStatus.CANCELLING.value
    provider.release.set()
    run = manager.wait_terminal(run_id)
    assert run["status"] == RunStatus.CANCELLED.value
    events = list(manager.events(run_id))
    assert [event.type.value for event in events] == ["chunk", "cancelled"]
    assert manager.cancel(run_id)["status"] == RunStatus.CANCELLED.value


def test_run_http_endpoints(tmp_path):
    mini, manager = make_manager(tmp_path, GoodStreamProvider())
    client = TestClient(create_app(mini, manager))
    response = client.post("/v1/runs", json=payload())
    assert response.status_code == 200
    run_id = response.json()["run_id"]
    run = manager.wait_terminal(run_id)
    assert run["status"] == RunStatus.COMPLETED.value

    status = client.get(f"/v1/runs/{run_id}")
    assert status.status_code == 200
    assert status.json()["last_seq"] == 3

    events = client.get(f"/v1/runs/{run_id}/events")
    assert events.status_code == 200
    assert "data:" in events.text
    replay = client.get(
        f"/v1/runs/{run_id}/events",
        headers={"Last-Event-ID": "2"},
    )
    assert 'id: 3' in replay.text
    assert "id: 2" not in replay.text

    missing = client.get("/v1/runs/not-found")
    assert missing.status_code == 404

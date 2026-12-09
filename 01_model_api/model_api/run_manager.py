from __future__ import annotations

import threading
import time
import uuid

from .mini_gateway import MiniGateway
from .run_events import RunEvent, RunEventType
from .run_store import RunStatus, RunStore


class RunRequestError(ValueError):
    def __init__(self, error: dict) -> None:
        super().__init__(error.get("error", {}).get("message", "invalid run request"))
        self.error = error


class RunManager:
    """在后台线程执行 Gateway stream，并将事件持久化到 SQLite。"""

    def __init__(self, mini: MiniGateway, store: RunStore) -> None:
        self.mini = mini
        self.store = store
        self._cancel_events: dict[str, threading.Event] = {}
        self._threads: dict[str, threading.Thread] = {}
        self._condition = threading.Condition()

    def create(self, payload: dict) -> str:
        request, error = self.mini.build_request(payload)
        if error is not None or request is None:
            raise RunRequestError(error or {"error": {"message": "invalid request"}})
        run_id = uuid.uuid4().hex
        self.store.create_run(run_id)
        self.store.set_status(run_id, RunStatus.RUNNING)
        cancel_event = threading.Event()
        self._cancel_events[run_id] = cancel_event
        thread = threading.Thread(
            target=self._produce,
            args=(run_id, request, cancel_event),
            daemon=True,
            name=f"run-{run_id}",
        )
        self._threads[run_id] = thread
        thread.start()
        return run_id

    def _append(
        self,
        run_id: str,
        event_type: RunEventType,
        *,
        text: str = "",
        finish_reason=None,
        usage=None,
        error_code=None,
    ) -> None:
        try:
            self.store.append_event(
                run_id,
                event_type,
                text=text,
                finish_reason=finish_reason,
                usage=usage,
                error_code=error_code,
            )
        except ValueError:
            return
        finally:
            with self._condition:
                self._condition.notify_all()

    def _produce(self, run_id: str, request, cancel_event: threading.Event) -> None:
        iterator = None
        try:
            iterator = iter(self.mini.gateway.stream(request))
            while True:
                if cancel_event.is_set():
                    self._close_iterator(iterator)
                    self._append(run_id, RunEventType.CANCELLED)
                    return
                try:
                    event = next(iterator)
                except StopIteration:
                    self._append(
                        run_id,
                        RunEventType.ERROR,
                        error_code="stream_incomplete",
                    )
                    return
                if cancel_event.is_set():
                    self._close_iterator(iterator)
                    self._append(run_id, RunEventType.CANCELLED)
                    return
                if event.kind == "chunk":
                    self._append(run_id, RunEventType.CHUNK, text=event.text)
                    continue
                if event.error_code is not None:
                    self._append(
                        run_id,
                        RunEventType.ERROR,
                        error_code=event.error_code,
                        usage=event.usage,
                    )
                else:
                    self._append(
                        run_id,
                        RunEventType.DONE,
                        finish_reason=event.finish_reason,
                        usage=event.usage,
                    )
                return
        except Exception:
            self._append(run_id, RunEventType.ERROR, error_code="stream_failed")
        finally:
            if iterator is not None:
                self._close_iterator(iterator)

    @staticmethod
    def _close_iterator(iterator) -> None:
        close = getattr(iterator, "close", None)
        if close is not None:
            try:
                close()
            except Exception:
                pass

    def get(self, run_id: str) -> dict | None:
        return self.store.get_run(run_id)

    def cancel(self, run_id: str) -> dict | None:
        run = self.store.get_run(run_id)
        if run is None:
            return None
        if run["status"] in {
            RunStatus.COMPLETED.value,
            RunStatus.CANCELLED.value,
            RunStatus.FAILED.value,
        }:
            return run
        self.store.set_status(run_id, RunStatus.CANCELLING)
        event = self._cancel_events.get(run_id)
        if event is not None:
            event.set()
        with self._condition:
            self._condition.notify_all()
        return self.store.get_run(run_id)

    def events(self, run_id: str, after: int = 0):
        run = self.store.get_run(run_id)
        if run is None:
            return
        last_seq = max(0, after)
        while True:
            events = self.store.list_after(run_id, last_seq)
            for event in events:
                last_seq = event.seq
                yield event
            run = self.store.get_run(run_id)
            if run is None or run["status"] in {
                RunStatus.COMPLETED.value,
                RunStatus.CANCELLED.value,
                RunStatus.FAILED.value,
            }:
                return
            with self._condition:
                self._condition.wait(timeout=0.5)

    def wait_terminal(self, run_id: str, timeout: float = 5.0) -> dict | None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            run = self.store.get_run(run_id)
            if run and run["status"] in {
                RunStatus.COMPLETED.value,
                RunStatus.CANCELLED.value,
                RunStatus.FAILED.value,
            }:
                return run
            time.sleep(0.02)
        return self.store.get_run(run_id)

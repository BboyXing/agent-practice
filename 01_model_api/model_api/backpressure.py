from __future__ import annotations

import threading
from contextlib import contextmanager


class BackpressureError(RuntimeError):
    pass


class ConcurrencyGate:
    """限制同时在途的模型调用数量；拿不到槽位时快速失败。"""

    def __init__(self, max_in_flight: int) -> None:
        if max_in_flight <= 0:
            raise ValueError("max_in_flight 必须为正数")
        self.max_in_flight = max_in_flight
        self._slots = threading.BoundedSemaphore(max_in_flight)

    @contextmanager
    def slot(self, timeout: float = 0.0):
        acquired = self._slots.acquire(timeout=timeout)
        if not acquired:
            raise BackpressureError("in-flight 并发已达上限")
        try:
            yield
        finally:
            self._slots.release()

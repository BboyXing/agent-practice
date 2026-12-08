from __future__ import annotations

import threading
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitConfig:
    rpm: int
    burst: int = 1

    def __post_init__(self) -> None:
        if self.rpm <= 0:
            raise ValueError("rpm 必须为正数")
        if self.burst <= 0:
            raise ValueError("burst 必须为正数")


@dataclass(frozen=True)
class RateDecision:
    allowed: bool
    retry_after_seconds: float = 0.0


@dataclass
class _Bucket:
    tokens: float
    last_refill: float


class PerModelRateLimiter:
    """按 provider:model 独立分桶的 token bucket。"""

    def __init__(self, clock=time.monotonic) -> None:
        self._clock = clock
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()

    def allow(self, key: str, config: RateLimitConfig) -> RateDecision:
        now = self._clock()
        rate_per_second = config.rpm / 60
        with self._lock:
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(tokens=float(config.burst), last_refill=now)
                self._buckets[key] = bucket
            elapsed = max(0.0, now - bucket.last_refill)
            bucket.tokens = min(float(config.burst), bucket.tokens + elapsed * rate_per_second)
            bucket.last_refill = now
            if bucket.tokens >= 1:
                bucket.tokens -= 1
                return RateDecision(True)
            retry_after = (1 - bucket.tokens) / rate_per_second
            return RateDecision(False, retry_after)

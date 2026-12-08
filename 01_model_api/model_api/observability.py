from __future__ import annotations

import math
from dataclasses import dataclass

from .gateway import GatewayTraceEvent
from .result import TokenUsage


@dataclass(frozen=True)
class ModelPrice:
    input_per_million: float
    output_per_million: float


@dataclass(frozen=True)
class CostEntry:
    trace_id: str
    provider: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    cost: float


class CostLedger:
    def __init__(self) -> None:
        self.entries: list[CostEntry] = []

    def record(self, event: GatewayTraceEvent, price: ModelPrice) -> CostEntry:
        usage = event.usage or TokenUsage()
        cost = (
            usage.prompt_tokens / 1_000_000 * price.input_per_million
            + usage.completion_tokens / 1_000_000 * price.output_per_million
        )
        entry = CostEntry(
            trace_id=event.trace_id,
            provider=event.provider,
            model=event.model,
            prompt_tokens=usage.prompt_tokens,
            completion_tokens=usage.completion_tokens,
            cost=cost,
        )
        self.entries.append(entry)
        return entry

    def total(self) -> float:
        return sum(entry.cost for entry in self.entries)


class Metrics:
    def __init__(self) -> None:
        self.success = 0
        self.failure = 0
        self.latencies_ms: list[float] = []

    def record(self, event: GatewayTraceEvent) -> None:
        if event.status == "ok":
            self.success += 1
        else:
            self.failure += 1
        self.latencies_ms.append(event.total_ms)

    @property
    def success_rate(self) -> float:
        total = self.success + self.failure
        return self.success / total if total else 0.0

    @property
    def p95_latency_ms(self) -> float:
        if not self.latencies_ms:
            return 0.0
        values = sorted(self.latencies_ms)
        index = max(0, math.ceil(0.95 * len(values)) - 1)
        return values[index]

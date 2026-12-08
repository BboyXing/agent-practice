from __future__ import annotations

import random
import time
import uuid
from contextlib import nullcontext
from dataclasses import dataclass, field
from typing import Iterator

from .messages import Message
from .options import ModelOptions
from .provider import ModelProvider
from .retry import RETRYABLE
from .result import ModelResult, TokenUsage
from .streams import ModelStreamEvent
from .backpressure import BackpressureError, ConcurrencyGate


@dataclass(frozen=True)
class ProviderCapabilities:
    supports_tools: bool = False
    supports_streaming: bool = False
    supports_json_schema: bool = False


@dataclass
class ProviderSpec:
    name: str
    model: str
    provider: ModelProvider
    capabilities: ProviderCapabilities


@dataclass(frozen=True)
class Route:
    alias: str
    candidates: tuple[str, ...]
    required_capabilities: frozenset[str] = frozenset()


@dataclass
class GatewayRequest:
    route: str
    messages: list[Message]
    options: ModelOptions = field(default_factory=ModelOptions)
    tenant_id: str = "default"
    trace_id: str | None = None
    required_capabilities: frozenset[str] = frozenset()


@dataclass
class GatewayTraceEvent:
    trace_id: str
    provider: str
    model: str
    attempt: int
    status: str
    error_code: str | None
    usage: TokenUsage | None
    total_ms: float
    ttft_ms: float | None = None
    tenant_id: str = "default"


class Gateway:
    """统一模型调用入口：路由、能力检查、fallback、Trace。"""

    def __init__(
        self,
        routes: dict[str, Route],
        providers: dict[str, ProviderSpec],
        max_attempts_per_candidate: int = 2,
        sleep_fn=time.sleep,
        gate: ConcurrencyGate | None = None,
        gate_timeout: float = 0.0,
    ) -> None:
        self.routes = routes
        self.providers = providers
        self.max_attempts_per_candidate = max_attempts_per_candidate
        self.sleep_fn = sleep_fn
        self.gate = gate
        self.gate_timeout = gate_timeout
        self.trace: list[GatewayTraceEvent] = []

    def _slot(self):
        return self.gate.slot(self.gate_timeout) if self.gate is not None else nullcontext()

    def generate(self, request: GatewayRequest) -> ModelResult:
        route = self.routes.get(request.route)
        if route is None:
            return ModelResult(ok=False, error_code="unknown_route", retryable=False)

        trace_id = request.trace_id or uuid.uuid4().hex
        last_result: ModelResult | None = None
        attempted = 0

        for name in route.candidates:
            spec = self.providers.get(name)
            if spec is None:
                continue
            required = route.required_capabilities | request.required_capabilities
            if not self._capable(spec, required):
                continue
            for candidate_attempt in range(1, self.max_attempts_per_candidate + 1):
                attempted += 1
                started = time.monotonic()
                try:
                    with self._slot():
                        result = spec.provider.generate(request.messages, request.options)
                except BackpressureError:
                    return ModelResult(ok=False, error_code="backpressure", retryable=True)
                elapsed_ms = (time.monotonic() - started) * 1000
                self.trace.append(
                    GatewayTraceEvent(
                        trace_id=trace_id,
                        provider=spec.name,
                        model=spec.model,
                        attempt=attempted,
                        status="ok" if result.ok else "failed",
                        error_code=result.error_code,
                        usage=result.usage,
                        total_ms=elapsed_ms,
                        tenant_id=request.tenant_id,
                    )
                )
                if result.ok:
                    return result
                last_result = result
                if (
                    result.error_code not in RETRYABLE
                    or candidate_attempt == self.max_attempts_per_candidate
                ):
                    break
                self.sleep_fn(min(2 ** (candidate_attempt - 1), 4) + random.random() / 10)

        if attempted == 0:
            return ModelResult(ok=False, error_code="capability_not_supported", retryable=False)
        return last_result if last_result is not None else ModelResult(
            ok=False, error_code="no_candidate", retryable=False
        )

    def stream(self, request: GatewayRequest) -> Iterator[ModelStreamEvent]:
        """流式调用：首 token 前可 fallback，首 token 后只允许终态结束。"""
        route = self.routes.get(request.route)
        if route is None:
            yield ModelStreamEvent(kind="done", error_code="unknown_route")
            return

        trace_id = request.trace_id or uuid.uuid4().hex
        attempted = 0
        last_error: str | None = None

        for name in route.candidates:
            spec = self.providers.get(name)
            if spec is None:
                continue
            required = (
                route.required_capabilities
                | request.required_capabilities
                | frozenset({"supports_streaming"})
            )
            if not self._capable(spec, required):
                continue
            stream_method = getattr(spec.provider, "stream", None)
            if stream_method is None:
                continue

            attempted += 1
            started = time.monotonic()
            emitted = False
            try:
                with self._slot():
                    for event in stream_method(request.messages, request.options):
                        if event.kind == "chunk":
                            emitted = True
                            yield event
                        elif event.kind == "done":
                            elapsed_ms = event.total_ms or (time.monotonic() - started) * 1000
                            self.trace.append(
                                GatewayTraceEvent(
                                    trace_id=trace_id,
                                    provider=spec.name,
                                    model=spec.model,
                                    attempt=attempted,
                                    status="ok" if event.error_code is None else "failed",
                                    error_code=event.error_code,
                                    usage=event.usage,
                                    total_ms=elapsed_ms,
                                    ttft_ms=event.ttft_ms,
                                    tenant_id=request.tenant_id,
                                )
                            )
                            if event.error_code is not None and not emitted:
                                last_error = event.error_code
                                break
                            yield event
                            return
            except BackpressureError:
                yield ModelStreamEvent(kind="done", error_code="backpressure")
                return
            except Exception:
                if emitted:
                    self.trace.append(
                        GatewayTraceEvent(
                            trace_id=trace_id,
                            provider=spec.name,
                            model=spec.model,
                            attempt=attempted,
                            status="failed",
                            error_code="stream_failed",
                            usage=None,
                            total_ms=(time.monotonic() - started) * 1000,
                            tenant_id=request.tenant_id,
                        )
                    )
                    yield ModelStreamEvent(kind="done", error_code="stream_failed")
                    return
                self.trace.append(
                    GatewayTraceEvent(
                        trace_id=trace_id,
                        provider=spec.name,
                        model=spec.model,
                        attempt=attempted,
                        status="failed",
                        error_code="stream_failed",
                        usage=None,
                        total_ms=(time.monotonic() - started) * 1000,
                        tenant_id=request.tenant_id,
                    )
                )
                continue

            # 流没有显式终态
            if emitted:
                self.trace.append(
                    GatewayTraceEvent(
                        trace_id=trace_id,
                        provider=spec.name,
                        model=spec.model,
                        attempt=attempted,
                        status="failed",
                        error_code="stream_incomplete",
                        usage=None,
                        total_ms=(time.monotonic() - started) * 1000,
                        tenant_id=request.tenant_id,
                    )
                )
                yield ModelStreamEvent(kind="done", error_code="stream_incomplete")
                return

        if attempted == 0:
            yield ModelStreamEvent(kind="done", error_code="capability_not_supported")
        else:
            yield ModelStreamEvent(kind="done", error_code=last_error or "stream_failed")

    @staticmethod
    def _capable(spec: ProviderSpec, required: frozenset[str]) -> bool:
        return all(bool(getattr(spec.capabilities, name, False)) for name in required)

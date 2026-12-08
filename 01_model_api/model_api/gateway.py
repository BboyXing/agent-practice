from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Sequence

from .messages import Message
from .options import ModelOptions
from .provider import ModelProvider
from .result import ModelResult, TokenUsage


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


class Gateway:
    """统一模型调用入口：路由、能力检查、fallback、Trace。"""

    def __init__(self, routes: dict[str, Route], providers: dict[str, ProviderSpec]) -> None:
        self.routes = routes
        self.providers = providers
        self.trace: list[GatewayTraceEvent] = []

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
            if not self._capable(spec, route.required_capabilities):
                continue
            attempted += 1
            started = time.monotonic()
            result = spec.provider.generate(request.messages, request.options)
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
                )
            )
            if result.ok:
                return result
            last_result = result

        if attempted == 0:
            return ModelResult(ok=False, error_code="capability_not_supported", retryable=False)
        return last_result if last_result is not None else ModelResult(
            ok=False, error_code="no_candidate", retryable=False
        )

    @staticmethod
    def _capable(spec: ProviderSpec, required: frozenset[str]) -> bool:
        return all(bool(getattr(spec.capabilities, name, False)) for name in required)

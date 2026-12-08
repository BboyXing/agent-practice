from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field

from model_api import (
    BackpressureError,
    ConcurrencyGate,
    FinishReason,
    Gateway,
    GatewayRequest,
    Message,
    MiniGateway,
    ModelResult,
    ModelStreamEvent,
    ProviderCapabilities,
    ProviderSpec,
    Route,
    TokenUsage,
)


class Answer(BaseModel):
    answer: str = Field(min_length=1)


class FakeProvider:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def generate(self, messages, options):
        result = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        return result


class FakeStreamingProvider:
    def stream(self, messages, options):
        yield ModelStreamEvent(kind="chunk", text="流式")
        yield ModelStreamEvent(kind="chunk", text="回答")
        yield ModelStreamEvent(
            kind="done",
            finish_reason=FinishReason.STOP,
            usage=TokenUsage(total_tokens=4),
        )


def ok(text):
    return ModelResult(ok=True, text=text, usage=TokenUsage(total_tokens=3))


def main() -> None:
    good = FakeProvider([ok("来自 good 的回答")])
    flaky = FakeProvider([ModelResult(ok=False, error_code="rate_limited", retryable=True)])
    repair = FakeProvider(
        [
            ok(json.dumps({"answer": ""})),
            ok(json.dumps({"answer": "修复后的回答"})),
        ]
    )
    no_schema = FakeProvider([ok("{}")])
    streamer = FakeStreamingProvider()

    providers = {
        "good": ProviderSpec("good", "good-model", good, ProviderCapabilities()),
        "flaky": ProviderSpec("flaky", "flaky-model", flaky, ProviderCapabilities()),
        "repair": ProviderSpec(
            "repair", "repair-model", repair, ProviderCapabilities(supports_json_schema=True)
        ),
        "no_schema": ProviderSpec(
            "no_schema", "no-schema-model", no_schema, ProviderCapabilities()
        ),
        "streamer": ProviderSpec(
            "streamer",
            "stream-model",
            streamer,
            ProviderCapabilities(supports_streaming=True),
        ),
    }
    routes = {
        "good": Route("good", ("good",)),
        "fallback": Route("fallback", ("flaky", "good")),
        "repair": Route("repair", ("repair",)),
        "no_schema": Route("no_schema", ("no_schema",)),
        "stream": Route("stream", ("streamer",)),
    }
    gateway = Gateway(routes, providers, sleep_fn=lambda _: None)
    mini = MiniGateway(gateway)
    base = {"model": "good", "messages": [{"role": "user", "content": "hi"}]}

    print("1. 正常调用")
    print(mini.chat_completions(base)["choices"][0]["message"]["content"])

    print("\n2. 限流重试后 fallback")
    trace_start = len(gateway.trace)
    fallback = mini.chat_completions({**base, "model": "fallback"})
    print(fallback["choices"][0]["message"]["content"])
    print(
        "attempts:",
        [(e.provider, e.attempt, e.error_code) for e in gateway.trace[trace_start:]],
    )

    print("\n3. 结构化输出 + repair")
    fixed = mini.chat_completions_structured({**base, "model": "repair"}, Answer)
    print(fixed["choices"][0]["message"]["content"], "| provider calls:", repair.calls)

    print("\n4. 能力不支持")
    print(mini.chat_completions_structured({**base, "model": "no_schema"}, Answer))

    print("\n5. SSE 流式")
    for frame in mini.chat_completions_stream({**base, "model": "stream"}):
        if '"content"' in frame or "finish_reason" in frame:
            print(frame.strip())

    print("\n6. 未知路由")
    print(mini.chat_completions({**base, "model": "missing"}))

    print("\n7. backpressure 快速失败")
    gate = ConcurrencyGate(1)
    with gate.slot():
        try:
            with gate.slot(timeout=0):
                pass
        except BackpressureError as exc:
            print(type(exc).__name__, str(exc))


if __name__ == "__main__":
    main()

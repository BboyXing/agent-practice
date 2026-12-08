import json

from model_api import (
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


class FakeProvider:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def generate(self, messages, options):
        result = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        return result


def make_mini(results, supports_json_schema=True):
    provider = FakeProvider(results)
    spec = ProviderSpec(
        "fake",
        "fake-model",
        provider,
        ProviderCapabilities(supports_json_schema=supports_json_schema),
    )
    gateway = Gateway({"default": Route("default", ("fake",))}, {"fake": spec}, sleep_fn=lambda _: None)
    return MiniGateway(gateway), provider


def base(response_format):
    return {
        "model": "default",
        "messages": [{"role": "user", "content": "hi"}],
        "response_format": response_format,
    }


def test_json_object_rejects_empty_and_preserves_usage():
    usage = TokenUsage(prompt_tokens=3, completion_tokens=0, total_tokens=3, cached_tokens=1)
    mini, _ = make_mini([ModelResult(ok=True, text="", usage=usage)])
    response = mini.chat_completions(base({"type": "json_object"}))
    assert response["error"]["type"] == "invalid_output"
    assert response["usage"]["cached_tokens"] == 1


def test_json_object_rejects_invalid_and_truncated():
    mini, _ = make_mini([ModelResult(ok=True, text='{"answer":')])
    response = mini.chat_completions(base({"type": "json_object"}))
    assert response["error"]["type"] == "invalid_output"


def test_json_schema_validates_and_repairs():
    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string", "minLength": 1}},
        "required": ["answer"],
        "additionalProperties": False,
    }
    mini, provider = make_mini(
        [
            ModelResult(ok=True, text=json.dumps({"answer": ""})),
            ModelResult(ok=True, text=json.dumps({"answer": "ok"})),
        ]
    )
    response = mini.chat_completions(
        base({"type": "json_schema", "json_schema": {"name": "Answer", "schema": schema}})
    )
    assert json.loads(response["choices"][0]["message"]["content"]) == {"answer": "ok"}
    assert provider.calls == 2


def test_stream_plus_response_format_is_rejected():
    mini, _ = make_mini([ModelResult(ok=True, text='{"answer":"ok"}')])
    frames = list(
        mini.chat_completions_stream(
            {**base({"type": "json_object"}), "stream": True}
        )
    )
    assert "invalid_request" in "".join(frames)
    assert frames[-1] == "data: [DONE]\n\n"


class IncompleteStreamProvider:
    def stream(self, messages, options):
        yield ModelStreamEvent(kind="chunk", text="A", ttft_ms=12.0)


def test_output_then_disconnect_is_stream_incomplete_not_stop():
    provider = IncompleteStreamProvider()
    spec = ProviderSpec(
        "fake",
        "fake-model",
        provider,
        ProviderCapabilities(supports_streaming=True),
    )
    gateway = Gateway({"default": Route("default", ("fake",))}, {"fake": spec})
    mini = MiniGateway(gateway)
    frames = list(
        mini.chat_completions_stream(
            {"model": "default", "messages": [{"role": "user", "content": "hi"}]}
        )
    )
    joined = "".join(frames)
    assert "stream_incomplete" in joined
    assert '"finish_reason": "error"' in joined
    assert '"finish_reason": "stop"' not in joined

import json

from model_api import (
    FinishReason,
    Gateway,
    Message,
    ModelStreamEvent,
    ModelResult,
    ProviderCapabilities,
    ProviderSpec,
    Route,
    TokenUsage,
)
from model_api.mini_gateway import MiniGateway
from prompting import PromptBundle, PromptRegistry


class FakeProvider:
    def generate(self, messages, options):
        return ModelResult(ok=True, text="你好", trace_id="cmpl-1", usage=TokenUsage(total_tokens=3))


def make_mini_gateway():
    provider = FakeProvider()
    spec = ProviderSpec("deepseek", "deepseek-chat", provider, ProviderCapabilities())
    gateway = Gateway({"default": Route("default", ("deepseek",))}, {"deepseek": spec})
    return MiniGateway(gateway)


def test_chat_completions_returns_openai_shape():
    mini = make_mini_gateway()
    response = mini.chat_completions(
        {
            "model": "default",
            "messages": [{"role": "user", "content": "hi"}],
            "temperature": 0.2,
            "max_tokens": 100,
        }
    )
    assert response["object"] == "chat.completion"
    assert response["choices"][0]["message"]["content"] == "你好"
    assert response["usage"]["total_tokens"] == 3


def test_missing_model_returns_error():
    response = make_mini_gateway().chat_completions(
        {"messages": [{"role": "user", "content": "hi"}]}
    )
    assert response["error"]["type"] == "bad_request"


def test_invalid_temperature_returns_error():
    response = make_mini_gateway().chat_completions(
        {
            "model": "default",
            "messages": [{"role": "user", "content": "hi"}],
            "temperature": 5,
        }
    )
    assert response["error"]["type"] == "invalid_request"


def test_empty_messages_returns_error():
    response = make_mini_gateway().chat_completions({"model": "default", "messages": []})
    assert response["error"]["type"] == "bad_request"


class FakeStreamingProvider:
    def __init__(self, events):
        self.events = list(events)
        self.calls = 0

    def stream(self, messages, options):
        self.calls += 1
        yield from self.events


def streaming_gateway(providers, candidates=None):
    specs = {
        name: ProviderSpec(
            name,
            f"{name}-model",
            provider,
            ProviderCapabilities(supports_streaming=True),
        )
        for name, provider in providers.items()
    }
    route = Route("a", tuple(candidates or providers))
    return Gateway({"a": route}, specs, sleep_fn=lambda _: None)


def payload():
    return {"model": "a", "messages": [{"role": "user", "content": "hi"}]}


def test_stream_returns_openai_chunks_and_done():
    provider = FakeStreamingProvider(
        [
            ModelStreamEvent(kind="chunk", text="你"),
            ModelStreamEvent(kind="chunk", text="好"),
            ModelStreamEvent(kind="done", finish_reason=FinishReason.STOP),
        ]
    )
    mini = MiniGateway(streaming_gateway({"a": provider}))
    frames = list(mini.chat_completions_stream(payload()))
    joined = "".join(frames)
    assert '"content": "你"' in joined
    assert '"content": "好"' in joined
    assert '"finish_reason": "stop"' in joined
    assert frames[-1] == "data: [DONE]\n\n"
    assert json.loads(frames[1].removeprefix("data: ").strip())["choices"][0]["delta"]["content"] == "你"


def test_stream_falls_back_before_first_token():
    first = FakeStreamingProvider([ModelStreamEvent(kind="done", error_code="stream_failed")])
    second = FakeStreamingProvider(
        [
            ModelStreamEvent(kind="chunk", text="B"),
            ModelStreamEvent(kind="done", finish_reason=FinishReason.STOP),
        ]
    )
    mini = MiniGateway(streaming_gateway({"a": first, "b": second}))
    joined = "".join(mini.chat_completions_stream(payload()))
    assert '"content": "B"' in joined
    assert first.calls == 4 and second.calls == 1


def test_stream_does_not_fallback_after_first_token():
    first = FakeStreamingProvider(
        [
            ModelStreamEvent(kind="chunk", text="A"),
            ModelStreamEvent(kind="done", error_code="stream_failed"),
        ]
    )
    second = FakeStreamingProvider(
        [ModelStreamEvent(kind="chunk", text="B"), ModelStreamEvent(kind="done")]
    )
    mini = MiniGateway(streaming_gateway({"a": first, "b": second}))
    joined = "".join(mini.chat_completions_stream(payload()))
    assert '"content": "A"' in joined
    assert '"content": "B"' not in joined
    assert first.calls == 1 and second.calls == 0


class RecordingProvider:
    def __init__(self):
        self.messages = None

    def generate(self, messages, options):
        self.messages = list(messages)
        return ModelResult(ok=True, text="ok")


def test_prompt_id_is_rendered_by_mini_gateway():
    provider = RecordingProvider()
    spec = ProviderSpec("a", "a-model", provider, ProviderCapabilities())
    gateway = Gateway({"default": Route("default", ("a",))}, {"a": spec})
    registry = PromptRegistry()
    registry.register(
        PromptBundle(
            id="ticket",
            version="1.0.0",
            system_template="你是工单助手。",
            user_template="{user_input}",
            variables=("user_input",),
            status="active",
        )
    )
    mini = MiniGateway(gateway, prompt_registry=registry)
    response = mini.chat_completions(
        {
            "model": "default",
            "prompt_id": "ticket",
            "variables": {"user_input": "客户无法登录"},
        }
    )
    assert response["choices"][0]["message"]["content"] == "ok"
    assert provider.messages[0].content == "你是工单助手。"
    assert provider.messages[1].content == "客户无法登录"


def test_prompt_id_missing_variable_returns_error():
    provider = RecordingProvider()
    spec = ProviderSpec("a", "a-model", provider, ProviderCapabilities())
    gateway = Gateway({"default": Route("default", ("a",))}, {"a": spec})
    registry = PromptRegistry()
    registry.register(
        PromptBundle(
            id="ticket",
            version="1.0.0",
            system_template="你是工单助手。",
            user_template="{user_input}",
            variables=("user_input",),
            status="active",
        )
    )
    mini = MiniGateway(gateway, prompt_registry=registry)
    response = mini.chat_completions(
        {"model": "default", "prompt_id": "ticket", "variables": {}}
    )
    assert response["error"]["type"] == "prompt_error"

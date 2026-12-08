from model_api import (
    Gateway,
    Message,
    ModelResult,
    ProviderCapabilities,
    ProviderSpec,
    Route,
    TokenUsage,
)
from model_api.mini_gateway import MiniGateway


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

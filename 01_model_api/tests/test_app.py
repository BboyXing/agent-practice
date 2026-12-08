from fastapi.testclient import TestClient

from app import create_app
from model_api import (
    Gateway,
    MiniGateway,
    ModelResult,
    ModelStreamEvent,
    PerModelRateLimiter,
    ProviderCapabilities,
    ProviderSpec,
    RateLimitConfig,
    Route,
)


class FakeProvider:
    def __init__(self, result):
        self.result = result

    def generate(self, messages, options):
        return self.result


class FakeStreamingProvider:
    def stream(self, messages, options):
        yield ModelStreamEvent(kind="chunk", text="A")
        yield ModelStreamEvent(kind="done")


def make_client(result):
    if isinstance(result, ModelStreamEvent):
        provider = FakeStreamingProvider()
        caps = ProviderCapabilities(supports_streaming=True)
    else:
        provider = FakeProvider(result)
        caps = ProviderCapabilities()
    spec = ProviderSpec("fake", "fake-model", provider, caps)
    gateway = Gateway({"default": Route("default", ("fake",))}, {"fake": spec})
    return TestClient(create_app(MiniGateway(gateway)))


def test_healthz():
    response = make_client(ModelResult(ok=True, text="ok")).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_chat_completions_http():
    response = make_client(ModelResult(ok=True, text="ok")).post(
        "/v1/chat/completions",
        json={"model": "default", "messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 200
    assert response.json()["choices"][0]["message"]["content"] == "ok"


def test_stream_http_returns_sse():
    response = make_client(ModelStreamEvent(kind="done")).post(
        "/v1/chat/completions",
        json={
            "model": "default",
            "messages": [{"role": "user", "content": "hi"}],
            "stream": True,
        },
    )
    assert response.status_code == 200
    assert "text/event-stream" in response.headers["content-type"]
    assert "data: [DONE]" in response.text


def test_stream_with_response_format_is_400():
    response = make_client(ModelStreamEvent(kind="done")).post(
        "/v1/chat/completions",
        json={
            "model": "default",
            "messages": [{"role": "user", "content": "hi"}],
            "stream": True,
            "response_format": {"type": "json_object"},
        },
    )
    assert response.status_code == 400


def test_rate_limit_returns_429_and_retry_after():
    provider = FakeProvider(ModelResult(ok=True, text="ok"))
    spec = ProviderSpec(
        "fake",
        "fake-model",
        provider,
        ProviderCapabilities(),
        RateLimitConfig(rpm=60, burst=1),
    )
    gateway = Gateway(
        {"default": Route("default", ("fake",))},
        {"fake": spec},
        rate_limiter=PerModelRateLimiter(),
    )
    client = TestClient(create_app(MiniGateway(gateway)))
    request = {"model": "default", "messages": [{"role": "user", "content": "hi"}]}
    assert client.post("/v1/chat/completions", json=request).status_code == 200
    response = client.post("/v1/chat/completions", json=request)
    assert response.status_code == 429
    assert "Retry-After" in response.headers

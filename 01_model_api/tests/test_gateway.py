from model_api import (
    FinishReason,
    Gateway,
    GatewayRequest,
    Message,
    ModelOptions,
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


def ok(text="你好"):
    return ModelResult(ok=True, text=text, usage=TokenUsage(total_tokens=3))


def make_gateway(
    route,
    deepseek_caps,
    openai_caps,
    deepseek_result=None,
    openai_result=None,
    sleep_fn=lambda _: None,
):
    deepseek = FakeProvider([deepseek_result or ok("deepseek")])
    openai = FakeProvider([openai_result or ok("openai")])
    providers = {
        "deepseek": ProviderSpec("deepseek", "deepseek-chat", deepseek, deepseek_caps),
        "openai": ProviderSpec("openai", "gpt-5", openai, openai_caps),
    }
    return Gateway({route.alias: route}, providers, sleep_fn=sleep_fn), deepseek, openai


def test_route_alias_selects_first_candidate():
    gateway, deepseek, openai = make_gateway(
        Route("default", ("deepseek", "openai")),
        ProviderCapabilities(),
        ProviderCapabilities(),
    )
    result = gateway.generate(GatewayRequest(route="default", messages=[Message("user", "hi")]))
    assert result.ok and result.text == "deepseek"
    assert deepseek.calls == 1 and openai.calls == 0


def test_capability_filter_skips_unqualified_provider():
    route = Route("tools", ("deepseek", "openai"), required_capabilities=frozenset({"supports_tools"}))
    gateway, deepseek, openai = make_gateway(
        route,
        ProviderCapabilities(supports_tools=False),
        ProviderCapabilities(supports_tools=True),
    )
    result = gateway.generate(GatewayRequest(route="tools", messages=[Message("user", "hi")]))
    assert result.ok and result.text == "openai"
    assert deepseek.calls == 0 and openai.calls == 1


def test_fallback_to_next_candidate_and_trace():
    route = Route("default", ("deepseek", "openai"))
    deepseek_fail = ModelResult(ok=False, error_code="rate_limited", retryable=True)
    gateway, deepseek, openai = make_gateway(
        route,
        ProviderCapabilities(),
        ProviderCapabilities(),
        deepseek_result=deepseek_fail,
        openai_result=ok("openai"),
    )
    result = gateway.generate(GatewayRequest(route="default", messages=[Message("user", "hi")]))
    assert result.ok and result.text == "openai"
    assert deepseek.calls == 4 and openai.calls == 1
    assert [event.provider for event in gateway.trace] == [
        "deepseek",
        "deepseek",
        "deepseek",
        "deepseek",
        "openai",
    ]
    assert gateway.trace[0].error_code == "rate_limited"


def test_retry_succeeds_on_same_candidate_before_fallback():
    provider = FakeProvider(
        [
            ModelResult(ok=False, error_code="rate_limited", retryable=True),
            ok("recovered"),
        ]
    )
    spec = ProviderSpec("deepseek", "deepseek-chat", provider, ProviderCapabilities())
    gateway = Gateway({"default": Route("default", ("deepseek",))}, {"deepseek": spec}, sleep_fn=lambda _: None)
    result = gateway.generate(GatewayRequest(route="default", messages=[Message("user", "hi")]))
    assert result.ok and result.text == "recovered"
    assert provider.calls == 2
    assert len(gateway.trace) == 2


def test_two_503_then_success():
    provider = FakeProvider(
        [
            ModelResult(ok=False, error_code="overloaded", retryable=True),
            ModelResult(ok=False, error_code="overloaded", retryable=True),
            ok("recovered"),
        ]
    )
    spec = ProviderSpec("deepseek", "deepseek-chat", provider, ProviderCapabilities())
    gateway = Gateway({"default": Route("default", ("deepseek",))}, {"deepseek": spec}, sleep_fn=lambda _: None)
    result = gateway.generate(GatewayRequest(route="default", messages=[Message("user", "hi")]))
    assert result.ok and provider.calls == 3


def test_non_retryable_error_does_not_retry():
    provider = FakeProvider([ModelResult(ok=False, error_code="auth_error", retryable=False)])
    spec = ProviderSpec("deepseek", "deepseek-chat", provider, ProviderCapabilities())
    gateway = Gateway({"default": Route("default", ("deepseek",))}, {"deepseek": spec}, sleep_fn=lambda _: None)
    result = gateway.generate(GatewayRequest(route="default", messages=[Message("user", "hi")]))
    assert not result.ok and result.error_code == "auth_error"
    assert provider.calls == 1


class FlakyStreamProvider:
    def __init__(self):
        self.calls = 0

    def stream(self, messages, options):
        self.calls += 1
        if self.calls <= 2:
            yield ModelStreamEvent(kind="done", error_code="overloaded")
            return
        yield ModelStreamEvent(kind="chunk", text="ok")
        yield ModelStreamEvent(kind="done", finish_reason=FinishReason.STOP)


def test_stream_retries_same_upstream_before_first_token():
    provider = FlakyStreamProvider()
    spec = ProviderSpec(
        "deepseek",
        "deepseek-chat",
        provider,
        ProviderCapabilities(supports_streaming=True),
    )
    gateway = Gateway(
        {"default": Route("default", ("deepseek",))},
        {"deepseek": spec},
        sleep_fn=lambda _: None,
    )
    events = list(gateway.stream(GatewayRequest(route="default", messages=[Message("user", "hi")])))
    assert provider.calls == 3
    assert events[0].text == "ok"
    assert events[-1].finish_reason == FinishReason.STOP
    assert [event.attempt for event in gateway.trace] == [1, 2, 3]


def test_no_capable_provider_returns_error():
    route = Route("tools", ("deepseek", "openai"), required_capabilities=frozenset({"supports_tools"}))
    gateway, deepseek, openai = make_gateway(
        route,
        ProviderCapabilities(),
        ProviderCapabilities(),
    )
    result = gateway.generate(GatewayRequest(route="tools", messages=[Message("user", "hi")]))
    assert not result.ok and result.error_code == "capability_not_supported"
    assert deepseek.calls == 0 and openai.calls == 0

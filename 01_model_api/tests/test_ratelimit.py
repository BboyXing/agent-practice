from model_api import (
    Gateway,
    GatewayRequest,
    Message,
    ModelResult,
    PerModelRateLimiter,
    ProviderCapabilities,
    ProviderSpec,
    RateLimitConfig,
    Route,
)


class FakeProvider:
    def generate(self, messages, options):
        return ModelResult(ok=True, text="ok")


def test_rate_limits_are_isolated_per_model_and_recover():
    now = [0.0]
    limiter = PerModelRateLimiter(clock=lambda: now[0])
    a = ProviderSpec(
        "a", "model-a", FakeProvider(), ProviderCapabilities(), RateLimitConfig(rpm=60, burst=1)
    )
    b = ProviderSpec(
        "b", "model-b", FakeProvider(), ProviderCapabilities(), RateLimitConfig(rpm=60, burst=1)
    )
    gateway = Gateway(
        {"a": Route("a", ("a",)), "b": Route("b", ("b",))},
        {"a": a, "b": b},
        rate_limiter=limiter,
    )

    first = gateway.generate(GatewayRequest(route="a", messages=[Message("user", "hi")]))
    exhausted = gateway.generate(GatewayRequest(route="a", messages=[Message("user", "hi")]))
    other = gateway.generate(GatewayRequest(route="b", messages=[Message("user", "hi")]))
    assert first.ok
    assert exhausted.error_code == "rate_limited"
    assert exhausted.retry_after_seconds > 0
    assert other.ok

    now[0] = 60.0
    recovered = gateway.generate(GatewayRequest(route="a", messages=[Message("user", "hi")]))
    assert recovered.ok

from model_api import (
    Gateway,
    GatewayRequest,
    Message,
    ModelResult,
    ProviderCapabilities,
    ProviderSpec,
    Route,
    TokenUsage,
    TraceStore,
)


class FakeProvider:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def generate(self, messages, options):
        result = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        return result


def test_trace_store_persists_attempts(tmp_path):
    store = TraceStore(tmp_path / "trace.db")
    provider = FakeProvider(
        [
            ModelResult(ok=False, error_code="overloaded", retryable=True),
            ModelResult(
                ok=True,
                text="ok",
                usage=TokenUsage(
                    prompt_tokens=2,
                    completion_tokens=3,
                    total_tokens=5,
                    cached_tokens=1,
                    reasoning_tokens=1,
                ),
            ),
        ]
    )
    spec = ProviderSpec("fake", "fake-model", provider, ProviderCapabilities())
    gateway = Gateway(
        {"default": Route("default", ("fake",))},
        {"fake": spec},
        sleep_fn=lambda _: None,
        trace_store=store,
    )
    gateway.generate(
        GatewayRequest(
            route="default",
            messages=[Message("user", "hi")],
            tenant_id="tenant-a",
        )
    )
    rows = store.list_traces()
    assert len(rows) == 2
    assert rows[0]["error_code"] == "overloaded"
    assert rows[0]["is_retry"] == 0
    assert rows[1]["is_retry"] == 1
    assert rows[1]["tenant_id"] == "tenant-a"
    assert rows[1]["total_tokens"] == 5
    assert rows[1]["cached_tokens"] == 1
    assert rows[1]["reasoning_tokens"] == 1
    store.close()

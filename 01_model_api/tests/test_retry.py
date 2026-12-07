from model_api import Message, ModelOptions, ModelResult, call_with_policy


class FlakyProvider:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def generate(self, messages, options):
        result = self.results[min(self.calls, len(self.results) - 1)]
        self.calls += 1
        return result


def test_retries_then_succeeds():
    provider = FlakyProvider(
        [
            ModelResult(ok=False, error_code="timeout", retryable=True),
            ModelResult(ok=False, error_code="rate_limited", retryable=True),
            ModelResult(ok=True, text="ok"),
        ]
    )
    result = call_with_policy(provider, [Message("user", "hi")], ModelOptions(), attempts=3)
    assert result.ok and provider.calls == 3


def test_non_retryable_stops_immediately():
    provider = FlakyProvider([ModelResult(ok=False, error_code="auth_error", retryable=False)])
    result = call_with_policy(provider, [Message("user", "hi")], ModelOptions(), attempts=3)
    assert not result.ok and provider.calls == 1

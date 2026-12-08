import threading

import pytest

from model_api import (
    BackpressureError,
    ConcurrencyGate,
    Gateway,
    GatewayRequest,
    Message,
    ModelResult,
    ModelStreamEvent,
    ProviderCapabilities,
    ProviderSpec,
    Route,
)


def test_gate_rejects_when_full_and_releases():
    gate = ConcurrencyGate(1)
    with gate.slot():
        with pytest.raises(BackpressureError):
            with gate.slot(timeout=0):
                pass
    with gate.slot(timeout=0):
        pass


class BlockingProvider:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def generate(self, messages, options):
        self.entered.set()
        self.release.wait(timeout=2)
        return ModelResult(ok=True, text="ok")


def test_gateway_returns_backpressure_when_full():
    provider = BlockingProvider()
    spec = ProviderSpec("fake", "fake-model", provider, ProviderCapabilities())
    gateway = Gateway(
        {"default": Route("default", ("fake",))},
        {"fake": spec},
        gate=ConcurrencyGate(1),
    )
    request = GatewayRequest(route="default", messages=[Message("user", "hi")])
    result = {}

    thread = threading.Thread(target=lambda: result.setdefault("first", gateway.generate(request)))
    thread.start()
    assert provider.entered.wait(timeout=2)
    second = gateway.generate(request)
    assert second.error_code == "backpressure"
    provider.release.set()
    thread.join(timeout=2)
    assert result["first"].ok


class BlockingStreamProvider:
    def __init__(self):
        self.entered = threading.Event()
        self.release = threading.Event()

    def stream(self, messages, options):
        self.entered.set()
        self.release.wait(timeout=2)
        yield ModelStreamEvent(kind="done")


def test_stream_returns_backpressure_when_full():
    provider = BlockingStreamProvider()
    spec = ProviderSpec(
        "fake",
        "fake-model",
        provider,
        ProviderCapabilities(supports_streaming=True),
    )
    gateway = Gateway(
        {"default": Route("default", ("fake",))},
        {"fake": spec},
        gate=ConcurrencyGate(1),
    )
    request = GatewayRequest(route="default", messages=[Message("user", "hi")])
    thread = threading.Thread(target=lambda: list(gateway.stream(request)))
    thread.start()
    assert provider.entered.wait(timeout=2)
    events = list(gateway.stream(request))
    assert events[-1].error_code == "backpressure"
    provider.release.set()
    thread.join(timeout=2)

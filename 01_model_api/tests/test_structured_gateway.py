import json
from typing import Literal

from pydantic import BaseModel

from model_api import (
    Gateway,
    MiniGateway,
    ModelResult,
    ProviderCapabilities,
    ProviderSpec,
    Route,
)


class RouteOut(BaseModel):
    queue: Literal["account", "payment", "technical"]
    priority: Literal["low", "normal", "high"]
    reason: str


class FakeProvider:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = 0
        self.messages_by_call = []

    def generate(self, messages, options):
        self.messages_by_call.append(list(messages))
        output = self.outputs[min(self.calls, len(self.outputs) - 1)]
        self.calls += 1
        return output


def valid(queue="account"):
    return ModelResult(
        ok=True,
        text=json.dumps(
            {"queue": queue, "priority": "normal", "reason": "客户无法登录"}
        ),
    )


def make_mini(outputs, supports_json_schema=True):
    provider = FakeProvider(outputs)
    spec = ProviderSpec(
        "fake",
        "fake-model",
        provider,
        ProviderCapabilities(supports_json_schema=supports_json_schema),
    )
    gateway = Gateway({"default": Route("default", ("fake",))}, {"fake": spec})
    return MiniGateway(gateway), provider


def payload():
    return {"model": "default", "messages": [{"role": "user", "content": "客户无法登录"}]}


def test_structured_response_contains_validated_json():
    mini, provider = make_mini([valid()])
    response = mini.chat_completions_structured(payload(), RouteOut)
    content = json.loads(response["choices"][0]["message"]["content"])
    assert content["queue"] == "account"
    assert "queue" in provider.messages_by_call[0][0].content


def test_structured_request_requires_json_schema_capability():
    mini, _ = make_mini([valid()], supports_json_schema=False)
    response = mini.chat_completions_structured(payload(), RouteOut)
    assert response["error"]["type"] == "capability_not_supported"


def test_structured_request_repairs_invalid_value():
    mini, provider = make_mini([valid(queue="finance"), valid(queue="account")])
    response = mini.chat_completions_structured(payload(), RouteOut)
    content = json.loads(response["choices"][0]["message"]["content"])
    assert content["queue"] == "account"
    assert provider.calls == 2


def test_structured_request_reports_failure_after_repair_exhausted():
    mini, provider = make_mini([valid(queue="finance")])
    response = mini.chat_completions_structured(payload(), RouteOut, max_repair_attempts=1)
    assert response["error"]["type"] == "invalid_output"
    assert provider.calls == 2

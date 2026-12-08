import json
from typing import Literal

from pydantic import BaseModel

from model_api import Message, ModelOptions, ModelResult, repair_structured


class Route(BaseModel):
    queue: Literal["account", "payment", "technical"]
    priority: Literal["low", "normal", "high"]
    reason: str


class FakeGenerate:
    def __init__(self, outputs):
        self.outputs = list(outputs)
        self.calls = 0
        self.messages_by_call = []

    def __call__(self, messages, options):
        self.messages_by_call.append(list(messages))
        output = self.outputs[min(self.calls, len(self.outputs) - 1)]
        self.calls += 1
        return output


def ok_text(payload):
    return ModelResult(ok=True, text=json.dumps(payload))


def test_success_on_first_attempt():
    gen = FakeGenerate([ok_text({"queue": "account", "priority": "normal", "reason": "登录失败"})])
    result = repair_structured(gen, Route, [Message("user", "x")], ModelOptions())
    assert result.ok and result.attempts == 1
    assert result.value.queue == "account"


def test_repairs_once_with_specific_errors():
    gen = FakeGenerate(
        [
            ok_text({"queue": "finance", "priority": "normal", "reason": "登录失败"}),
            ok_text({"queue": "account", "priority": "normal", "reason": "登录失败"}),
        ]
    )
    result = repair_structured(gen, Route, [Message("user", "x")], ModelOptions())
    assert result.ok and result.attempts == 2
    assert result.value.queue == "account"
    assert "queue" in gen.messages_by_call[1][-1].content


def test_exhausts_repair_attempts():
    gen = FakeGenerate([ok_text({"queue": "finance", "priority": "normal", "reason": "登录失败"})])
    result = repair_structured(gen, Route, [Message("user", "x")], ModelOptions(), max_repair_attempts=2)
    assert not result.ok and result.attempts == 3
    assert result.last_errors


def test_model_error_stops_without_repair():
    gen = FakeGenerate([ModelResult(ok=False, error_code="rate_limited")])
    result = repair_structured(gen, Route, [Message("user", "x")], ModelOptions())
    assert not result.ok and result.attempts == 1
    assert result.last_errors == ["model_error: rate_limited"]

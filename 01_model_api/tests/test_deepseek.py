import json

import pytest
from pydantic import BaseModel

from model_api import DeepSeekClient, FinishReason, Message, ModelOptions
from model_api.deepseek import StructuredOutputError


class FakeResp:
    def __init__(self, status_code, data, headers=None):
        self.status_code = status_code
        self._data = data
        self.headers = headers or {}

    def json(self):
        return self._data


class FakeHTTP:
    def __init__(self, resp):
        self.resp = resp
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append(("post", json, headers))
        return self.resp


class FakeStreamHTTP:
    def __init__(self, lines):
        self._lines = lines
        self.status_code = 200

    def stream(self, method, url, json=None, headers=None, timeout=None):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def iter_lines(self):
        return iter(self._lines)


class Route(BaseModel):
    queue: str
    priority: str
    reason: str


def test_generate_builds_payload_and_returns_ok():
    http = FakeHTTP(
        FakeResp(
            200,
            {
                "id": "cmpl-1",
                "choices": [{"message": {"content": "你好"}}],
                "usage": {"prompt_tokens": 5, "completion_tokens": 2, "total_tokens": 7},
            },
        )
    )
    client = DeepSeekClient(api_key="k", http=http)
    result = client.generate([Message("user", "hi")], ModelOptions())
    assert result.ok and result.text == "你好" and result.trace_id == "cmpl-1"
    assert result.usage.total_tokens == 7
    assert result.usage.prompt_tokens == 5
    payload = http.calls[0][1]
    assert payload["model"] == "deepseek-chat"
    assert payload["stream"] is False


def test_rate_limit_is_retryable():
    http = FakeHTTP(FakeResp(429, {"error": {"message": "quota"}}))
    client = DeepSeekClient(api_key="k", http=http)
    result = client.generate([Message("user", "hi")], ModelOptions())
    assert not result.ok and result.error_code == "rate_limited" and result.retryable


def test_stream_captures_ttft_and_terminal_event():
    lines = [
        'data: {"choices":[{"delta":{"content":"你"}}]}',
        "",
        'data: {"choices":[{"delta":{"content":"好"},"finish_reason":"stop"}],"usage":{"total_tokens":3}}',
        "",
        "data: [DONE]",
    ]
    client = DeepSeekClient(api_key="k", http=FakeStreamHTTP(lines))
    events = list(client.stream([Message("user", "hi")], ModelOptions()))
    text = "".join(e.text for e in events if e.kind == "chunk")
    done = events[-1]
    assert text == "你好"
    assert done.kind == "done" and done.finish_reason == FinishReason.STOP
    assert done.usage.total_tokens == 3
    assert done.ttft_ms is not None and done.total_ms is not None


def test_structured_output_parses_and_validates():
    raw = json.dumps({"queue": "account", "priority": "normal", "reason": "密码重置后无法登录"})
    http = FakeHTTP(FakeResp(200, {"choices": [{"message": {"content": raw}}]}))
    client = DeepSeekClient(api_key="k", http=http)
    out = client.generate_structured([Message("user", "x")], ModelOptions(), Route)
    assert out.queue == "account"
    assert http.calls[0][1]["response_format"] == {"type": "json_object"}
    assert "queue" in http.calls[0][1]["messages"][0]["content"]


def test_structured_output_rejects_bad_json():
    http = FakeHTTP(FakeResp(200, {"choices": [{"message": {"content": "不是JSON"}}]}))
    client = DeepSeekClient(api_key="k", http=http)
    with pytest.raises(StructuredOutputError):
        client.generate_structured([Message("user", "x")], ModelOptions(), Route)

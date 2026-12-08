from model_api import FinishReason, Message, ModelOptions, OpenAIResponsesClient


class FakeResp:
    def __init__(self, status_code, data):
        self.status_code = status_code
        self._data = data
        self.headers = {}

    def json(self):
        return self._data


class FakeHTTP:
    def __init__(self, resp):
        self.resp = resp
        self.calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, json, headers))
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


def test_responses_generate_maps_output_usage_and_text_format():
    data = {
        "id": "resp_1",
        "status": "completed",
        "output": [
            {
                "type": "message",
                "content": [{"type": "output_text", "text": "hello"}],
            }
        ],
        "usage": {
            "input_tokens": 10,
            "output_tokens": 5,
            "total_tokens": 15,
            "input_tokens_details": {"cached_tokens": 3},
            "output_tokens_details": {"reasoning_tokens": 2},
        },
    }
    http = FakeHTTP(FakeResp(200, data))
    client = OpenAIResponsesClient(api_key="k", model="gpt-test", http=http)
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    result = client.generate(
        [Message("user", "hi")],
        ModelOptions(response_format={"type": "json_schema", "json_schema": {"name": "A", "schema": schema}}),
    )
    assert result.ok and result.text == "hello"
    assert result.usage.cached_tokens == 3
    assert result.usage.reasoning_tokens == 2
    assert result.finish_reason == FinishReason.STOP
    payload = http.calls[0][1]
    assert "input" in payload and "messages" not in payload
    assert payload["max_output_tokens"] == 400
    assert payload["text"]["format"]["type"] == "json_schema"


def test_responses_stream_maps_typed_events_and_ttft():
    lines = [
        'data: {"type":"response.output_text.delta","delta":"你"}',
        "",
        'data: {"type":"response.completed","response":{"status":"completed","usage":{"input_tokens":1,"output_tokens":1,"total_tokens":2}}}',
        "",
    ]
    client = OpenAIResponsesClient(api_key="k", http=FakeStreamHTTP(lines))
    events = list(client.stream([Message("user", "hi")], ModelOptions()))
    assert events[0].kind == "chunk" and events[0].text == "你"
    done = events[-1]
    assert done.finish_reason == FinishReason.STOP
    assert done.ttft_ms is not None
    assert done.usage.total_tokens == 2


def test_responses_stream_without_terminal_is_incomplete():
    lines = ['data: {"type":"response.output_text.delta","delta":"你"}', ""]
    client = OpenAIResponsesClient(api_key="k", http=FakeStreamHTTP(lines))
    events = list(client.stream([Message("user", "hi")], ModelOptions()))
    assert events[-1].error_code == "stream_incomplete"

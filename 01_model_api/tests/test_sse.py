from model_api.sse import parse_sse


def test_parse_chunks_and_done():
    lines = [
        'data: {"choices":[{"delta":{"content":"你"}}]}',
        "",
        'data: {"choices":[{"delta":{"content":"好"}}]}',
        "",
        "data: [DONE]",
        "",
    ]
    events = list(parse_sse(lines))
    assert events[0]["choices"][0]["delta"]["content"] == "你"
    assert events[-1]["done"] is True


def test_comment_lines_are_ignored():
    lines = [": keep-alive", "", 'data: {"id":"cmpl-1"}', ""]
    events = list(parse_sse(lines))
    assert events[0]["id"] == "cmpl-1"

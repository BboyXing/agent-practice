from __future__ import annotations

import json
from typing import Any, Iterator


def parse_sse(lines: Iterator[str]) -> Iterator[dict[str, Any]]:
    """把 SSE 网络字节流解析成事件字典。空行是帧边界，: 开头是注释。"""
    data_parts: list[str] = []
    for raw in lines:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8", "replace")
        line = raw.rstrip("\r\n")
        if line == "":
            if data_parts:
                yield _parse_payload("\n".join(data_parts))
                data_parts = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("data:"):
            data_parts.append(line[5:].strip())
    if data_parts:
        yield _parse_payload("\n".join(data_parts))


def _parse_payload(payload: str) -> dict[str, Any]:
    if payload == "[DONE]":
        return {"done": True}
    try:
        obj = json.loads(payload)
    except json.JSONDecodeError:
        return {"done": False, "raw": payload}
    obj["done"] = False
    return obj

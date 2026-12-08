from __future__ import annotations

import uuid
from typing import Any

from .gateway import Gateway, GatewayRequest
from .messages import Message
from .options import ModelOptions


class MiniGateway:
    """把内部 Gateway 暴露成 OpenAI 兼容的 chat.completions 接口。"""

    def __init__(self, gateway: Gateway) -> None:
        self.gateway = gateway

    def chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        route = payload.get("model")
        if not route:
            return self._error("bad_request", "缺少 model（路由别名）", 400)

        raw_messages = payload.get("messages")
        if not isinstance(raw_messages, list) or not raw_messages:
            return self._error("bad_request", "messages 不能为空", 400)

        messages = [Message(m["role"], m.get("content") or "") for m in raw_messages]
        options = ModelOptions(
            temperature=payload.get("temperature", 0.1),
            max_tokens=payload.get("max_tokens", 400),
        )
        try:
            options.validate()
        except ValueError as exc:
            return self._error("invalid_request", str(exc), 400)

        result = self.gateway.generate(
            GatewayRequest(route=route, messages=messages, options=options)
        )
        if not result.ok:
            return self._error(result.error_code or "gateway_error", "gateway failed", 500)

        usage = None
        if result.usage is not None:
            usage = {
                "prompt_tokens": result.usage.prompt_tokens,
                "completion_tokens": result.usage.completion_tokens,
                "total_tokens": result.usage.total_tokens,
            }
        finish_reason = result.finish_reason.value if result.finish_reason else "stop"
        return {
            "id": result.trace_id or uuid.uuid4().hex,
            "object": "chat.completion",
            "model": route,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": result.text},
                    "finish_reason": finish_reason,
                }
            ],
            "usage": usage,
        }

    @staticmethod
    def _error(error_type: str, message: str, status: int) -> dict[str, Any]:
        return {"error": {"type": error_type, "message": message, "status": status}}

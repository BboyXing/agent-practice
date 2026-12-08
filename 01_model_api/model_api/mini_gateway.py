from __future__ import annotations

import json
import uuid
from typing import Any, Iterator

from pydantic import BaseModel

from .gateway import Gateway, GatewayRequest
from .messages import Message
from .options import ModelOptions
from prompting import PromptRegistry, PromptRenderError
from .repair import repair_structured


class MiniGateway:
    """把内部 Gateway 暴露成 OpenAI 兼容的 chat.completions 接口。"""

    def __init__(
        self,
        gateway: Gateway,
        prompt_registry: PromptRegistry | None = None,
    ) -> None:
        self.gateway = gateway
        self.prompt_registry = prompt_registry

    def _build_request(self, payload: dict[str, Any]) -> tuple[GatewayRequest | None, dict | None]:
        route = payload.get("model")
        if not route:
            return None, self._error("bad_request", "缺少 model（路由别名）", 400)

        if payload.get("prompt_id"):
            if self.prompt_registry is None:
                return None, self._error("bad_request", "未配置 PromptRegistry", 400)
            try:
                bundle = self.prompt_registry.get(
                    payload["prompt_id"], payload.get("prompt_version")
                )
                messages = bundle.render(payload.get("variables", {}))
            except (KeyError, PromptRenderError) as exc:
                return None, self._error("prompt_error", str(exc), 400)
        else:
            raw_messages = payload.get("messages")
            if not isinstance(raw_messages, list) or not raw_messages:
                return None, self._error("bad_request", "messages 不能为空", 400)
            messages = [Message(m["role"], m.get("content") or "") for m in raw_messages]
        options = ModelOptions(
            temperature=payload.get("temperature", 0.1),
            max_tokens=payload.get("max_tokens", 400),
        )
        try:
            options.validate()
        except ValueError as exc:
            return None, self._error("invalid_request", str(exc), 400)

        return GatewayRequest(route=route, messages=messages, options=options), None

    def chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        request, error = self._build_request(payload)
        if error is not None or request is None:
            return error or self._error("bad_request", "invalid request", 400)

        result = self.gateway.generate(request)
        if not result.ok:
            code = result.error_code or "gateway_error"
            status = {
                "unknown_route": 400,
                "capability_not_supported": 400,
                "invalid_request": 400,
                "backpressure": 429,
            }.get(code, 500)
            return self._error(code, "gateway failed", status)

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
            "model": request.route,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": result.text},
                    "finish_reason": finish_reason,
                }
            ],
            "usage": usage,
        }

    def chat_completions_stream(self, payload: dict[str, Any]) -> Iterator[str]:
        request, error = self._build_request(payload)
        if error is not None or request is None:
            yield self._sse(error or self._error("bad_request", "invalid request", 400))
            yield "data: [DONE]\n\n"
            return

        completion_id = uuid.uuid4().hex
        yield self._sse(
            {
                "id": completion_id,
                "object": "chat.completion.chunk",
                "model": request.route,
                "choices": [
                    {"index": 0, "delta": {"role": "assistant"}, "finish_reason": None}
                ],
            }
        )

        for event in self.gateway.stream(request):
            if event.kind == "chunk":
                yield self._sse(
                    {
                        "id": completion_id,
                        "object": "chat.completion.chunk",
                        "model": request.route,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"content": event.text},
                                "finish_reason": None,
                            }
                        ],
                    }
                )
                continue

            if event.error_code is not None:
                yield self._sse(
                    {"error": {"type": event.error_code, "message": "stream failed"}}
                )
            finish_reason = (
                event.finish_reason.value
                if event.finish_reason
                else ("error" if event.error_code else "stop")
            )
            yield self._sse(
                {
                    "id": completion_id,
                    "object": "chat.completion.chunk",
                    "model": request.route,
                    "choices": [{"index": 0, "delta": {}, "finish_reason": finish_reason}],
                }
            )
            yield "data: [DONE]\n\n"
            return

    def chat_completions_structured(
        self,
        payload: dict[str, Any],
        schema: type[BaseModel],
        max_repair_attempts: int = 2,
    ) -> dict[str, Any]:
        request, error = self._build_request(payload)
        if error is not None or request is None:
            return error or self._error("bad_request", "invalid request", 400)

        schema_text = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        request.messages = [
            Message(
                "system",
                "只输出一个 JSON 对象，不要输出 Markdown。必须严格符合以下 JSON Schema：\n"
                + schema_text,
            ),
            *request.messages,
        ]
        request.required_capabilities = frozenset({"supports_json_schema"})

        def generate(messages, options):
            return self.gateway.generate(
                GatewayRequest(
                    route=request.route,
                    messages=list(messages),
                    options=options,
                    tenant_id=request.tenant_id,
                    trace_id=request.trace_id,
                    required_capabilities=request.required_capabilities,
                )
            )

        repaired = repair_structured(
            generate,
            schema,
            request.messages,
            request.options,
            max_repair_attempts=max_repair_attempts,
        )
        if not repaired.ok or repaired.value is None:
            first_error = repaired.last_errors[0] if repaired.last_errors else ""
            code = (
                first_error.removeprefix("model_error: ")
                if first_error.startswith("model_error: ")
                else "invalid_output"
            )
            status = 400 if code in {"capability_not_supported", "unknown_route"} else 500
            return self._error(code, "structured output failed", status)

        return {
            "id": uuid.uuid4().hex,
            "object": "chat.completion",
            "model": request.route,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": repaired.value.model_dump_json(),
                    },
                    "finish_reason": "stop",
                }
            ],
            "usage": None,
        }

    @staticmethod
    def _sse(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    @staticmethod
    def _error(error_type: str, message: str, status: int) -> dict[str, Any]:
        return {"error": {"type": error_type, "message": message, "status": status}}

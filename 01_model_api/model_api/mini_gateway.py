from __future__ import annotations

import json
import uuid
from typing import Any, Iterator

from pydantic import BaseModel

from .gateway import Gateway, GatewayRequest
from .messages import Message
from .options import ModelOptions
from prompting import PromptRegistry, PromptRenderError
from .repair import repair_json, repair_structured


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
            response_format=payload.get("response_format"),
        )
        try:
            options.validate()
        except ValueError as exc:
            return None, self._error("invalid_request", str(exc), 400)

        return GatewayRequest(route=route, messages=messages, options=options), None

    def build_request(self, payload: dict[str, Any]) -> tuple[GatewayRequest | None, dict | None]:
        return self._build_request(payload)

    def chat_completions(self, payload: dict[str, Any]) -> dict[str, Any]:
        request, error = self._build_request(payload)
        if error is not None or request is None:
            return error or self._error("bad_request", "invalid request", 400)

        if request.options.response_format is not None:
            return self._chat_with_response_format(request)

        result = self.gateway.generate(request)
        if not result.ok:
            code = result.error_code or "gateway_error"
            status = {
                "unknown_route": 400,
                "capability_not_supported": 400,
                "invalid_request": 400,
                "backpressure": 429,
                "rate_limited": 429,
            }.get(code, 500)
            return self._error(
                code,
                "gateway failed",
                status,
                usage=result.usage,
                retry_after=result.retry_after_seconds,
            )

        return self._completion_response(result.text or "", request.route, result.usage)

    def chat_completions_stream(self, payload: dict[str, Any]) -> Iterator[str]:
        request, error = self._build_request(payload)
        if error is not None or request is None:
            yield self._sse(error or self._error("bad_request", "invalid request", 400))
            yield "data: [DONE]\n\n"
            return

        if request.options.response_format is not None:
            yield self._sse(
                self._error(
                    "invalid_request",
                    "stream=true 不支持 response_format",
                    400,
                )
            )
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
                    "ttft_ms": event.ttft_ms,
                    "total_ms": event.total_ms,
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
            return self._error(
                code,
                "structured output failed",
                status,
                usage=repaired.usage,
            )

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
            "usage": self._usage_dict(repaired.usage),
        }

    def _chat_with_response_format(self, request: GatewayRequest) -> dict[str, Any]:
        response_format = request.options.response_format or {}
        kind = response_format.get("type")
        if kind == "json_object":
            result = self.gateway.generate(request)
            if not result.ok:
                return self._error(
                    result.error_code or "gateway_error",
                    "gateway failed",
                    429 if result.error_code == "rate_limited" else 500,
                    usage=result.usage,
                    retry_after=result.retry_after_seconds,
                )
            text = (result.text or "").strip()
            try:
                data = json.loads(text)
                if not isinstance(data, dict):
                    raise ValueError("JSON 顶层必须是对象")
            except (json.JSONDecodeError, ValueError) as exc:
                return self._error(
                    "invalid_output",
                    f"json_object 校验失败: {exc}",
                    422,
                    usage=result.usage,
                )
            return self._completion_response(text, request.route, result.usage)

        if kind == "json_schema":
            js = response_format.get("json_schema") or {}
            schema = js.get("schema")
            if not isinstance(schema, dict):
                return self._error("invalid_request", "缺少 json_schema.schema", 400)
            schema_text = json.dumps(schema, ensure_ascii=False)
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

            repaired = repair_json(
                generate,
                schema,
                request.messages,
                request.options,
            )
            if not repaired.ok or repaired.value is None:
                first_error = repaired.last_errors[0] if repaired.last_errors else ""
                code = (
                    first_error.removeprefix("model_error: ")
                    if first_error.startswith("model_error: ")
                    else "invalid_output"
                )
                return self._error(
                    code,
                    "json_schema output failed",
                    400 if code == "capability_not_supported" else 422,
                    usage=repaired.usage,
                )
            return self._completion_response(
                json.dumps(repaired.value, ensure_ascii=False),
                request.route,
                repaired.usage,
            )

        return self._error("invalid_request", "不支持的 response_format", 400)

    def _completion_response(self, content: str, route: str, usage):
        return {
            "id": uuid.uuid4().hex,
            "object": "chat.completion",
            "model": route,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
            "usage": self._usage_dict(usage),
        }

    @staticmethod
    def _usage_dict(usage) -> dict[str, Any] | None:
        if usage is None:
            return None
        return {
            "prompt_tokens": usage.prompt_tokens,
            "completion_tokens": usage.completion_tokens,
            "total_tokens": usage.total_tokens,
            "cached_tokens": usage.cached_tokens,
            "reasoning_tokens": usage.reasoning_tokens,
        }

    @staticmethod
    def _sse(payload: dict[str, Any]) -> str:
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"

    @staticmethod
    def _error(
        error_type: str,
        message: str,
        status: int,
        *,
        usage=None,
        retry_after: float | None = None,
    ) -> dict[str, Any]:
        error = {"type": error_type, "message": message, "status": status}
        if retry_after is not None:
            error["retry_after_seconds"] = retry_after
        payload: dict[str, Any] = {"error": error}
        if usage is not None:
            payload["usage"] = MiniGateway._usage_dict(usage)
        return payload

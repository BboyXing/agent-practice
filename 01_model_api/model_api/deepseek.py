from __future__ import annotations

import json
import os
import time
from typing import Any, Iterator, Sequence

import httpx
from pydantic import BaseModel, ValidationError

from .messages import Message
from .options import ModelOptions
from .result import FinishReason, ModelResult, TokenUsage
from .streams import ModelStreamEvent


_FINISH_REASON_MAP = {
    "stop": FinishReason.STOP,
    "length": FinishReason.LENGTH,
    "max_output_tokens": FinishReason.LENGTH,
    "tool_calls": FinishReason.TOOL_CALLS,
    "function_call": FinishReason.TOOL_CALLS,
    "content_filter": FinishReason.CONTENT_FILTER,
}
from .sse import parse_sse


class StructuredOutputError(Exception):
    pass


class DeepSeekClient:
    """DeepSeek 的 OpenAI 兼容适配器：非流式 / 流式 / 结构化输出。"""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
        http: Any = None,
    ):
        self.api_key = api_key or os.environ.get("DEEPSEEK_API_KEY")
        self.base_url = (
            base_url or os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com"
        ).rstrip("/")
        self.model = model or os.environ.get("DEEPSEEK_MODEL") or "deepseek-chat"
        self.timeout = timeout
        self._http = http

    def _client(self) -> Any:
        return self._http if self._http is not None else httpx.Client(timeout=self.timeout)

    def _require_key(self) -> str:
        if not self.api_key:
            raise RuntimeError("缺少 DEEPSEEK_API_KEY：请复制 .env.example 为 .env 并填入 Key")
        return self.api_key

    def _payload(
        self,
        messages: Sequence[Message],
        options: ModelOptions,
        stream: bool = False,
        response_format: dict | None = None,
    ) -> dict:
        options.validate()
        body: dict[str, Any] = {
            "model": self.model,
            "messages": [m.as_dict() for m in messages],
            "temperature": options.temperature,
            "max_tokens": options.max_tokens,
            "stream": stream,
        }
        if options.top_p is not None:
            body["top_p"] = options.top_p
        if response_format is not None:
            body["response_format"] = response_format
        elif options.response_format is not None:
            if options.response_format.get("type") == "json_schema":
                body["response_format"] = {"type": "json_object"}
            else:
                body["response_format"] = options.response_format
        return body

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._require_key()}", "Content-Type": "application/json"}

    def generate(self, messages: Sequence[Message], options: ModelOptions) -> ModelResult:
        payload = self._payload(messages, options, stream=False)
        try:
            resp = self._client().post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=self._headers(),
                timeout=self.timeout,
            )
        except httpx.TimeoutException:
            return ModelResult(ok=False, error_code="timeout", retryable=True)
        except httpx.HTTPError:
            return ModelResult(ok=False, error_code="network_error", retryable=True)
        return self._result_from_response(resp)

    def _result_from_response(self, resp: Any) -> ModelResult:
        if resp.status_code < 300:
            data = resp.json()
            return ModelResult(
                ok=True,
                text=data["choices"][0]["message"]["content"],
                trace_id=data.get("id") or resp.headers.get("x-request-id"),
                usage=self._token_usage(data.get("usage")),
                finish_reason=self._finish_reason(data["choices"][0].get("finish_reason")),
            )
        return self._error_result(resp.status_code)

    def _finish_reason(self, raw: str | None) -> FinishReason | None:
        if raw is None:
            return None
        return _FINISH_REASON_MAP.get(raw, FinishReason.UNKNOWN)

    def _token_usage(self, data: dict | None) -> TokenUsage | None:
        if not data:
            return None
        prompt_details = data.get("prompt_tokens_details") or {}
        completion_details = data.get("completion_tokens_details") or {}
        return TokenUsage(
            prompt_tokens=data.get("prompt_tokens", 0),
            completion_tokens=data.get("completion_tokens", 0),
            total_tokens=data.get("total_tokens", 0),
            cached_tokens=data.get(
                "prompt_cache_hit_tokens",
                prompt_details.get("cached_tokens", 0),
            ),
            reasoning_tokens=completion_details.get("reasoning_tokens", 0),
        )

    def _error_result(self, status: int) -> ModelResult:
        if status in (401, 403):
            return ModelResult(ok=False, error_code="auth_error", retryable=False)
        if status == 429:
            return ModelResult(ok=False, error_code="rate_limited", retryable=True)
        if status >= 500:
            return ModelResult(ok=False, error_code="overloaded", retryable=True)
        return ModelResult(ok=False, error_code="bad_request", retryable=False)

    def stream(self, messages: Sequence[Message], options: ModelOptions) -> Iterator[ModelStreamEvent]:
        payload = self._payload(messages, options, stream=True)
        t0 = time.monotonic()
        ttft: float | None = None
        usage: dict | None = None
        finish_reason: str | None = None
        try:
            with self._client().stream(
                "POST",
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=self._headers(),
                timeout=self.timeout,
            ) as resp:
                if resp.status_code >= 300:
                    yield ModelStreamEvent(kind="done", error_code=self._error_result(resp.status_code).error_code)
                    return
                for event in parse_sse(resp.iter_lines()):
                    if event.get("done"):
                        break
                    choices = event.get("choices") or []
                    if not choices:
                        continue
                    delta = choices[0].get("delta") or {}
                    piece = delta.get("content") or ""
                    if piece:
                        if ttft is None:
                            ttft = (time.monotonic() - t0) * 1000
                        yield ModelStreamEvent(kind="chunk", text=piece)
                    if choices[0].get("finish_reason"):
                        finish_reason = self._finish_reason(choices[0]["finish_reason"])
                    if event.get("usage"):
                        usage = self._token_usage(event["usage"])
        except httpx.TimeoutException:
            yield ModelStreamEvent(kind="done", error_code="timeout")
            return
        yield ModelStreamEvent(
            kind="done",
            finish_reason=finish_reason,
            usage=usage,
            ttft_ms=ttft,
            total_ms=(time.monotonic() - t0) * 1000,
        )

    def generate_structured(
        self,
        messages: Sequence[Message],
        options: ModelOptions,
        schema: type[BaseModel],
    ) -> BaseModel:
        schema_text = json.dumps(schema.model_json_schema(), ensure_ascii=False, indent=2)
        system = Message(
            "system",
            "只输出一个 JSON 对象，不要输出 Markdown 或其他文本。"
            "必须严格符合以下 JSON Schema，不要增加未要求的字段：\n"
            f"{schema_text}",
        )
        payload = self._payload(
            [system, *messages], options, stream=False, response_format={"type": "json_object"}
        )
        try:
            resp = self._client().post(
                f"{self.base_url}/chat/completions",
                json=payload,
                headers=self._headers(),
                timeout=self.timeout,
            )
        except httpx.TimeoutException as e:
            raise StructuredOutputError("timeout") from e
        if resp.status_code >= 300:
            raise StructuredOutputError(self._error_result(resp.status_code).error_code)
        raw = resp.json()["choices"][0]["message"]["content"]
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            raise StructuredOutputError(f"模型输出不是合法 JSON: {e}") from e
        try:
            return schema.model_validate(data)
        except ValidationError as e:
            raise StructuredOutputError(f"结构校验失败: {e}") from e

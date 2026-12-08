from __future__ import annotations

import os
import time
from typing import Any, Iterator, Sequence

import httpx

from .messages import Message
from .options import ModelOptions
from .result import FinishReason, ModelResult, TokenUsage
from .sse import parse_sse
from .streams import ModelStreamEvent


class OpenAIResponsesClient:
    """OpenAI Responses API Adapter：input / text.format / typed SSE。"""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 60.0,
        http: Any = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.base_url = (base_url or "https://api.openai.com/v1").rstrip("/")
        self.model = model or os.environ.get("OPENAI_MODEL") or "gpt-5"
        self.timeout = timeout
        self._http = http

    def _client(self) -> Any:
        return self._http if self._http is not None else httpx.Client(timeout=self.timeout)

    def _headers(self) -> dict[str, str]:
        if not self.api_key:
            raise RuntimeError("缺少 OPENAI_API_KEY")
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    def _payload(self, messages: Sequence[Message], options: ModelOptions, stream: bool) -> dict:
        options.validate()
        body: dict[str, Any] = {
            "model": self.model,
            "input": [{"role": m.role, "content": m.content} for m in messages],
            "max_output_tokens": options.max_tokens,
            "stream": stream,
        }
        if options.temperature is not None:
            body["temperature"] = options.temperature
        if options.response_format is not None:
            kind = options.response_format.get("type")
            if kind == "json_schema":
                schema_config = options.response_format.get("json_schema") or {}
                body["text"] = {
                    "format": {
                        "type": "json_schema",
                        "name": schema_config.get("name", "response"),
                        "schema": schema_config.get("schema"),
                        "strict": schema_config.get("strict", True),
                    }
                }
            elif kind == "json_object":
                body["text"] = {"format": {"type": "json_object"}}
        return body

    def generate(self, messages: Sequence[Message], options: ModelOptions) -> ModelResult:
        try:
            resp = self._client().post(
                f"{self.base_url}/responses",
                json=self._payload(messages, options, stream=False),
                headers=self._headers(),
                timeout=self.timeout,
            )
        except httpx.TimeoutException:
            return ModelResult(ok=False, error_code="timeout", retryable=True)
        except httpx.HTTPError:
            return ModelResult(ok=False, error_code="network_error", retryable=True)
        if resp.status_code >= 300:
            return self._error(resp.status_code)
        data = resp.json()
        return ModelResult(
            ok=True,
            text=self._extract_text(data),
            trace_id=data.get("id"),
            usage=self._usage(data.get("usage")),
            finish_reason=self._finish_reason(data),
        )

    def stream(self, messages: Sequence[Message], options: ModelOptions) -> Iterator[ModelStreamEvent]:
        started = time.monotonic()
        ttft = None
        usage: TokenUsage | None = None
        finish_reason = None
        terminal = False
        try:
            with self._client().stream(
                "POST",
                f"{self.base_url}/responses",
                json=self._payload(messages, options, stream=True),
                headers=self._headers(),
                timeout=self.timeout,
            ) as resp:
                if resp.status_code >= 300:
                    yield ModelStreamEvent(
                        kind="done",
                        error_code=self._error(resp.status_code).error_code,
                    )
                    return
                for event in parse_sse(resp.iter_lines()):
                    event_type = event.get("type")
                    if event_type == "response.output_text.delta":
                        text = event.get("delta") or ""
                        if text:
                            if ttft is None:
                                ttft = (time.monotonic() - started) * 1000
                            yield ModelStreamEvent(kind="chunk", text=text)
                    elif event_type == "response.completed":
                        response = event.get("response") or {}
                        usage = self._usage(response.get("usage"))
                        finish_reason = self._finish_reason(response)
                        terminal = True
                        break
                    elif event_type in {"error", "response.failed"}:
                        terminal = True
                        yield ModelStreamEvent(
                            kind="done",
                            error_code="stream_failed",
                            total_ms=(time.monotonic() - started) * 1000,
                            ttft_ms=ttft,
                        )
                        return
        except httpx.TimeoutException:
            yield ModelStreamEvent(kind="done", error_code="timeout")
            return
        if not terminal:
            yield ModelStreamEvent(
                kind="done",
                error_code="stream_incomplete",
                total_ms=(time.monotonic() - started) * 1000,
                ttft_ms=ttft,
            )
            return
        yield ModelStreamEvent(
            kind="done",
            finish_reason=finish_reason,
            usage=usage,
            ttft_ms=ttft,
            total_ms=(time.monotonic() - started) * 1000,
        )

    @staticmethod
    def _extract_text(data: dict) -> str:
        if isinstance(data.get("output_text"), str):
            return data["output_text"]
        parts: list[str] = []
        for item in data.get("output") or []:
            for content in item.get("content") or []:
                text = content.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)

    @staticmethod
    def _usage(data: dict | None) -> TokenUsage | None:
        if not data:
            return None
        return TokenUsage(
            prompt_tokens=data.get("input_tokens", 0),
            completion_tokens=data.get("output_tokens", 0),
            total_tokens=data.get("total_tokens", 0),
            cached_tokens=(data.get("input_tokens_details") or {}).get("cached_tokens", 0),
            reasoning_tokens=(data.get("output_tokens_details") or {}).get("reasoning_tokens", 0),
        )

    @staticmethod
    def _finish_reason(data: dict) -> FinishReason | None:
        if data.get("status") == "incomplete":
            reason = (data.get("incomplete_details") or {}).get("reason")
            return FinishReason.LENGTH if reason in {"max_output_tokens", "length"} else FinishReason.UNKNOWN
        if data.get("status") == "completed":
            return FinishReason.STOP
        return None

    @staticmethod
    def _error(status: int) -> ModelResult:
        if status in (401, 403):
            return ModelResult(ok=False, error_code="auth_error", retryable=False)
        if status == 429:
            return ModelResult(ok=False, error_code="rate_limited", retryable=True)
        if status >= 500:
            return ModelResult(ok=False, error_code="overloaded", retryable=True)
        return ModelResult(ok=False, error_code="bad_request", retryable=False)

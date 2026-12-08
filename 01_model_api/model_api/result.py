from dataclasses import dataclass
from enum import StrEnum


class FinishReason(StrEnum):
    STOP = "stop"
    LENGTH = "length"
    TOOL_CALLS = "tool_calls"
    CONTENT_FILTER = "content_filter"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class TokenUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    cached_tokens: int = 0
    reasoning_tokens: int = 0


@dataclass
class ModelResult:
    """Adapter 的统一返回：把「这次调用发生了什么」压缩成 Loop 可判断的字段。"""

    ok: bool
    text: str | None = None
    error_code: str | None = None
    retryable: bool = False
    trace_id: str | None = None
    usage: TokenUsage | None = None
    finish_reason: FinishReason | None = None
    retry_after_seconds: float | None = None

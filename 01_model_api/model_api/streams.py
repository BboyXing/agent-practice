from __future__ import annotations

from dataclasses import dataclass

from .result import FinishReason, TokenUsage


@dataclass
class ModelStreamEvent:
    """Adapter 归一化后的内部流事件，不直接暴露给客户端。"""

    kind: str  # "chunk" | "done"
    text: str = ""
    finish_reason: FinishReason | None = None
    usage: TokenUsage | None = None
    ttft_ms: float | None = None
    total_ms: float | None = None
    error_code: str | None = None

from __future__ import annotations

from dataclasses import asdict, dataclass
from enum import StrEnum

from .result import FinishReason, TokenUsage


class RunEventType(StrEnum):
    CHUNK = "chunk"
    DONE = "done"
    ERROR = "error"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class RunEvent:
    """面向客户端的一次 Run 事件，seq 在 EventStore.append 时分配。"""

    run_id: str
    seq: int
    type: RunEventType
    text: str = ""
    finish_reason: FinishReason | None = None
    usage: TokenUsage | None = None
    error_code: str | None = None

    @property
    def terminal(self) -> bool:
        return self.type in (
            RunEventType.DONE,
            RunEventType.ERROR,
            RunEventType.CANCELLED,
        )

    def as_dict(self) -> dict:
        data: dict = {
            "run_id": self.run_id,
            "seq": self.seq,
            "type": self.type.value,
        }
        if self.text:
            data["text"] = self.text
        if self.finish_reason is not None:
            data["finish_reason"] = self.finish_reason.value
        if self.usage is not None:
            data["usage"] = asdict(self.usage)
        if self.error_code is not None:
            data["error_code"] = self.error_code
        return data

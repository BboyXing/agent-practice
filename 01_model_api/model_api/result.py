from dataclasses import dataclass


@dataclass
class ModelResult:
    """Adapter 的统一返回：把「这次调用发生了什么」压缩成 Loop 可判断的字段。"""

    ok: bool
    text: str | None = None
    error_code: str | None = None
    retryable: bool = False
    trace_id: str | None = None

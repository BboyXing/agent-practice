from dataclasses import dataclass


@dataclass(frozen=True)
class ModelOptions:
    """一次模型调用的采样与输出预算。参数校验必须前置，失败发生在请求前。"""

    temperature: float = 0.1
    top_p: float | None = None
    max_tokens: int = 400
    response_format: dict | None = None

    def validate(self) -> None:
        if not 0 <= self.temperature <= 2:
            raise ValueError("temperature 必须在 0 到 2 之间")
        if self.top_p is not None and not 0 < self.top_p <= 1:
            raise ValueError("top_p 必须在 0 到 1 之间")
        if self.max_tokens <= 0:
            raise ValueError("max_tokens 必须为正数")

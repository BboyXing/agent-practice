from typing import Protocol, Sequence

from .messages import Message
from .options import ModelOptions
from .result import ModelResult


class ModelProvider(Protocol):
    """Loop 只依赖这个契约，不关心底层供应商。"""

    def generate(self, messages: Sequence[Message], options: ModelOptions) -> ModelResult: ...

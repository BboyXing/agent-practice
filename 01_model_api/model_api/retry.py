import random
import time

from .messages import Message
from .options import ModelOptions
from .provider import ModelProvider
from .result import ModelResult

RETRYABLE = {"timeout", "rate_limited", "overloaded", "network_error"}


def call_with_policy(
    provider: ModelProvider,
    messages: list[Message],
    options: ModelOptions,
    attempts: int = 3,
) -> ModelResult:
    """有分类、有预算、有终止语义的有限重试；只包无副作用的模型请求。"""
    for number in range(1, attempts + 1):
        result = provider.generate(messages, options)
        if result.ok or result.error_code not in RETRYABLE or number == attempts:
            return result
        time.sleep(min(2 ** (number - 1), 4) + random.random() / 10)
    raise AssertionError("unreachable")

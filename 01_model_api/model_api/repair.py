from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable, Sequence

from pydantic import BaseModel, ValidationError

from .messages import Message
from .options import ModelOptions
from .result import ModelResult


@dataclass
class RepairResult:
    ok: bool
    value: BaseModel | None = None
    attempts: int = 0
    last_errors: list[str] = field(default_factory=list)


def _format_errors(exc: Exception) -> list[str]:
    if isinstance(exc, ValidationError):
        return [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
    if isinstance(exc, json.JSONDecodeError):
        return [f"JSON 解析失败: {exc.msg}"]
    return [str(exc)]


def repair_structured(
    generate: Callable[[Sequence[Message], ModelOptions], ModelResult],
    schema: type[BaseModel],
    messages: Sequence[Message],
    options: ModelOptions,
    max_repair_attempts: int = 2,
) -> RepairResult:
    """有边界的结构化输出修复：首次输出 + 最多 max_repair_attempts 次修复。"""
    msgs = list(messages)
    last_errors: list[str] = []
    for attempt in range(1, max_repair_attempts + 2):
        result = generate(msgs, options)
        if not result.ok:
            return RepairResult(
                ok=False,
                attempts=attempt,
                last_errors=[f"model_error: {result.error_code}"],
            )
        if result.text is None:
            return RepairResult(ok=False, attempts=attempt, last_errors=["模型没有返回文本"])
        try:
            data = json.loads(result.text)
            value = schema.model_validate(data)
            return RepairResult(ok=True, value=value, attempts=attempt)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_errors = _format_errors(exc)
            msgs.append(
                Message(
                    "user",
                    "上次输出不符合契约，请只修正下列问题并重新输出合法 JSON：\n"
                    + "\n".join(last_errors),
                )
            )
    return RepairResult(ok=False, attempts=max_repair_attempts + 1, last_errors=last_errors)

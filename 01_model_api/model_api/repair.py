from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable, Sequence

from jsonschema import Draft202012Validator
from pydantic import BaseModel, ValidationError

from .messages import Message
from .options import ModelOptions
from .result import ModelResult, TokenUsage


@dataclass
class RepairResult:
    ok: bool
    value: BaseModel | None = None
    attempts: int = 0
    last_errors: list[str] = field(default_factory=list)
    usage: TokenUsage | None = None


@dataclass
class RepairJsonResult:
    ok: bool
    value: dict | None = None
    attempts: int = 0
    last_errors: list[str] = field(default_factory=list)
    usage: TokenUsage | None = None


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
    last_usage: TokenUsage | None = None
    for attempt in range(1, max_repair_attempts + 2):
        result = generate(msgs, options)
        if not result.ok:
            return RepairResult(
                ok=False,
                attempts=attempt,
                last_errors=[f"model_error: {result.error_code}"],
                usage=result.usage or last_usage,
            )
        last_usage = result.usage or last_usage
        if result.text is None:
            return RepairResult(
                ok=False,
                attempts=attempt,
                last_errors=["模型没有返回文本"],
                usage=last_usage,
            )
        try:
            data = json.loads(result.text)
            value = schema.model_validate(data)
            return RepairResult(ok=True, value=value, attempts=attempt, usage=last_usage)
        except (json.JSONDecodeError, ValidationError) as exc:
            last_errors = _format_errors(exc)
            msgs.append(
                Message(
                    "user",
                    "上次输出不符合契约，请只修正下列问题并重新输出合法 JSON：\n"
                    + "\n".join(last_errors),
                )
            )
    return RepairResult(
        ok=False,
        attempts=max_repair_attempts + 1,
        last_errors=last_errors,
        usage=last_usage,
    )


def repair_json(
    generate: Callable[[Sequence[Message], ModelOptions], ModelResult],
    schema: dict,
    messages: Sequence[Message],
    options: ModelOptions,
    max_repair_attempts: int = 2,
) -> RepairJsonResult:
    validator = Draft202012Validator(schema)
    msgs = list(messages)
    last_errors: list[str] = []
    last_usage: TokenUsage | None = None
    for attempt in range(1, max_repair_attempts + 2):
        result = generate(msgs, options)
        if not result.ok:
            return RepairJsonResult(
                ok=False,
                attempts=attempt,
                last_errors=[f"model_error: {result.error_code}"],
                usage=result.usage or last_usage,
            )
        last_usage = result.usage or last_usage
        if result.text is None:
            return RepairJsonResult(
                ok=False,
                attempts=attempt,
                last_errors=["模型没有返回文本"],
                usage=last_usage,
            )
        try:
            data = json.loads(result.text)
            if not isinstance(data, dict):
                raise ValueError("JSON 顶层必须是对象")
            errors = list(validator.iter_errors(data))
            if errors:
                raise ValueError("; ".join(
                    f"{'.'.join(str(p) for p in error.path) or '$'}: {error.message}"
                    for error in errors
                ))
            return RepairJsonResult(
                ok=True,
                value=data,
                attempts=attempt,
                usage=last_usage,
            )
        except (json.JSONDecodeError, ValueError) as exc:
            last_errors = [str(exc)]
            msgs.append(
                Message(
                    "user",
                    "上次输出不符合 JSON Schema，请只修正下列问题并重新输出合法 JSON：\n"
                    + "\n".join(last_errors),
                )
            )
    return RepairJsonResult(
        ok=False,
        attempts=max_repair_attempts + 1,
        last_errors=last_errors,
        usage=last_usage,
    )
